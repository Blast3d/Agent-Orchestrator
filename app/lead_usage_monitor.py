"""Watch one verified coordinator session independently of its model turn."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from background_usage import request_refresh
from coordinator_handoff import (Coordinator, FINISHED_RUN_STATUSES, MONITORED_QUOTA_MAX_AGE,
                                 OWNERS, digest, quota_reader, read_object)
from coordinator_transfer import receiving_owner, transfer
from task_store import timestamp, write_json
from usage_guard import Guard, file_lock, instant

NORMAL_SECONDS = 300
LOW_THRESHOLD = 20
LOW_SECONDS = 120
POLL_SECONDS = 5
RETRY_SECONDS = 30
IDLE_SECONDS = 12 * 60 * 60
STOP_STATUSES = ('idle', 'run_finished', 'handoff_pending', 'awaiting_claim', 'claimed')


def monitor_paths(coordinator, owner, session):
    key = digest([owner, session])[:24]
    paths = [coordinator.run / f'lead-usage-{key}.{suffix}' for suffix in ('lock', 'json')]
    if any(path.is_symlink() or path.resolve().parent != coordinator.run for path in paths):
        raise ValueError('Lead usage monitor state was redirected')
    return paths


def status_for(coordinator, state):
    try:
        lock, receipt = monitor_paths(coordinator, state['owner'], state['session'])
        # Inspect the durable result even after the process has stopped.
        if not receipt.exists():
            return None
        result = read_object(receipt)
        try:
            with file_lock(lock, timeout=0):
                running = False
        except TimeoutError:
            running = True
        return dict(result, running=running)
    except (OSError, ValueError, TimeoutError):
        return {'status': 'unavailable'}


def arm(run, owner, session, generation):
    """Start only an exact active session, never discover or take over another run."""
    try:
        coordinator = Coordinator(run)
        with file_lock(coordinator.lock):
            state = coordinator.read()
            coordinator.require_owner(state, owner, session, generation)
            if str(read_object(coordinator.run / 'run.json').get('status')).lower() in FINISHED_RUN_STATUSES:
                return {'status': 'run_finished'}
            lock, _ = monitor_paths(coordinator, owner, session)
            try:
                with file_lock(lock, timeout=0):
                    pass
            except TimeoutError:
                return {'status': 'already_running'}
            command = [sys.executable, str(Path(__file__).resolve()), '--run', str(coordinator.run),
                       '--owner', owner, '--session', session]
            kwargs = {'cwd': str(coordinator.workspace), 'stdin': subprocess.DEVNULL,
                      'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}
            if os.name == 'nt':
                kwargs['creationflags'] = (subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
                                           | subprocess.CREATE_NEW_PROCESS_GROUP)
            else:
                kwargs['start_new_session'] = True
            process = subprocess.Popen(command, **kwargs)
            return {'status': 'submitted', 'pid': process.pid}
    except (OSError, ValueError, TimeoutError) as exc:
        return {'status': 'unavailable', 'error': type(exc).__name__}


def check_once(coordinator, state, guard, *, attempt_transfer=True):
    """Queue coalesced quota collectors and evaluate the current saved checkpoint."""
    readiness = coordinator.readiness(guard=guard, refresh=False, fresh_for=MONITORED_QUOTA_MAX_AGE)
    remaining = readiness['remaining_pct']
    # Unknown usage also needs a prompt recheck, but cannot authorize a transfer.
    interval = LOW_SECONDS if remaining is None or remaining <= LOW_THRESHOLD else NORMAL_SECONDS
    receipt = {'status': 'watching', 'remaining_pct': remaining, 'refresh_seconds': interval,
               'generation': state['generation'], 'readiness': readiness['status'],
               'checked_at': timestamp()}
    if readiness.get('reason'):
        receipt['reason'] = readiness['reason']
    if readiness['status'] in ('handoff_pending', 'run_finished'):
        return dict(receipt, status=readiness['status'])
    source = quota_reader(OWNERS[state['owner']])
    quota = readiness.get('quota_at_check', {})
    if 'reading_status' in quota:
        receipt['source_reading_status'] = quota['reading_status']
    observations = [window['observed_at'] for window in quota.get('windows', [])
                    if not window['id'].endswith('-provider-block')]
    if observations:
        receipt['source_observed_at'] = min(observations, key=instant)
    failure = quota.get('provider_refresh_errors', {}).get(source)
    if failure and isinstance(failure.get('error'), str):
        receipt['source_refresh_error'] = {'at': failure['at'], 'error': failure['error'][:200]}
    receipt['source_refresh'] = request_refresh(guard.root, source, min_interval_seconds=interval)['status']
    if interval == LOW_SECONDS:
        try:
            target = receiving_owner(state['owner'])
            provider = quota_reader(OWNERS[target])
            if provider != source:
                receipt['receiver_refresh'] = request_refresh(
                    guard.root, provider, min_interval_seconds=LOW_SECONDS)['status']
        except (OSError, KeyError, ValueError):
            receipt['receiver_refresh'] = 'unavailable'
    if readiness['status'] == 'handoff_due' and attempt_transfer:
        receipt['transfer_attempted'] = True
        try:
            result = transfer(coordinator, state['checkpoint'], state['owner'], state['session'],
                              state['generation'], guard=guard, monitored=True)
        except (OSError, ValueError, TimeoutError) as exc:
            return dict(receipt, status='held', reason=type(exc).__name__)
        handoff = result.get('handoff', {})
        launch = handoff.get('launch', {})
        if (handoff.get('from'), handoff.get('from_session')) == (state['owner'], state['session']):
            if result.get('status') == 'handoff_ready':
                return dict(receipt, status='awaiting_claim', handoff_id=handoff['id'],
                            next_owner=handoff['to'], launch=launch.get('status'))
            if (result.get('status') == 'active' and result.get('owner') == handoff.get('to')
                    and result.get('session') == launch.get('session') and launch.get('claim_confirmed_at')):
                return dict(receipt, status='claimed', handoff_id=handoff['id'],
                            next_owner=handoff['to'], launch=launch.get('status'))
        return dict(receipt, status='held',
                    reason=result.get('transfer_reason', 'Coordinator or usage changed before transfer'))
    return receipt


def last_source_observation(receipt):
    if 'source_refresh' not in receipt:
        return receipt.get('last_source_observation')
    fields = ('source_observed_at', 'source_reading_status', 'remaining_pct', 'readiness', 'checked_at')
    return {field: receipt[field] for field in fields if field in receipt}


def watch(run, owner, session):
    coordinator = Coordinator(run)
    lock, receipt = monitor_paths(coordinator, owner, session)
    try:
        with file_lock(lock, timeout=0):
            guard = Guard()
            try:
                previous = read_object(receipt)
            except (OSError, ValueError):
                previous = {}
            idle_deadline = time.monotonic() + IDLE_SECONDS
            next_attempt = 0
            seen_generation = None
            while True:
                current = time.monotonic()
                state = coordinator.read()
                if (state['owner'], state['session']) != (owner, session):
                    return
                if state['generation'] != seen_generation:
                    seen_generation = state['generation']
                    idle_deadline = current + IDLE_SECONDS
                if current >= idle_deadline:
                    result = {'status': 'idle', 'checked_at': timestamp()}
                else:
                    result = check_once(coordinator, state, guard, attempt_transfer=current >= next_attempt)
                if 'source_refresh' not in result:
                    observation = last_source_observation(previous)
                    if observation is not None:
                        result['last_source_observation'] = observation
                if 'source_refresh_error' not in result:
                    last_error = previous.get('source_refresh_error') or previous.get('last_source_refresh_error')
                    if last_error is not None:
                        result['last_source_refresh_error'] = last_error
                if result.get('transfer_attempted'):
                    next_attempt = current + RETRY_SECONDS
                    result['last_attempt'] = {key: result[key] for key in ('status', 'reason', 'checked_at')
                                              if key in result}
                elif 'last_attempt' in previous:
                    result['last_attempt'] = previous['last_attempt']
                write_json(receipt, result)
                if result['status'] in STOP_STATUSES:
                    return
                previous = result
                time.sleep(POLL_SECONDS)
    except TimeoutError:
        return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--owner', choices=OWNERS, required=True)
    parser.add_argument('--session', required=True)
    args = parser.parse_args()
    watch(args.run, args.owner, args.session)


if __name__ == '__main__':
    main()
