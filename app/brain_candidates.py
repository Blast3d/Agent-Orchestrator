"""Shortlist related notes locally using rare identifiers, terms and phrases."""
from collections import Counter, defaultdict
from math import log

from brain_rare_pairs import rare_pairs
import re

STOP = frozenset("""a an or and of on is as in are can review accepted evidence task the to from for be
will under any at do should by not only with use using each all other when same before after it has this have
january february march april may june july august september october november december
that also but measured duration performance utc timing wall elapsed unknown lead reported provider tokens costs usage work project tested tests test check verified your into both across was then local new""".split())


def _terms(value):
    # Preserve version numbers and whole identifiers in addition to their components.
    words = re.sub(r'([a-z0-9])([A-Z])',r'\1 \2',value).lower()
    return [w for w in re.findall(r'[a-z]{3,}|\d+\.\d+', words) if w not in STOP]


def _features(r):
    title = _terms(r['title'][:400])[:32]
    body = _terms(r['content'][:3000])[:200]
    result = {w:1.0 for w in body}
    for tag in r.get('tags',[])[:16]:
        for term in _terms(tag[:80]):
            if term not in ('memory','accepted','task','review','procedure'):
                result[term] = 1.25
    for word in re.findall(r'\b[A-Za-z]+(?:_[A-Za-z]+)*\b', r['title']+' '+r['content'][:2000]):
        if '_' in word or re.search('[a-z][A-Z]', word):
            result[word.lower().replace('_','')] = 5
    result.update({w:2.5 for w in title})
    for words in (body, title):
        for x,y in zip(words,words[1:]):
            result[x+' '+y] = 1.5 if words is body else 3
    return result


def propose(records, *, limit=4):
    records = {r['id']:r for r in records}
    if limit <= 0:
        return
    size = len(records)
    # A secondary, length-normalized comparison favors notes sharing rare
    # evidence over long reports with many incidental overlaps. It cannot
    # independently admit a pair rejected by the main evidence threshold.
    similarities = {(pair['source_id'],pair['target_id']):pair
                    for pair in rare_pairs(records.values(),limit=limit)}
    terms = {i:_features(r) for i,r in records.items()}
    postings = defaultdict(list)
    for i,doc in terms.items():
        for word in doc:
            postings[word].append(i)
    weights = {k:1+log((size+1)/(len(p)+1)) for k,p in postings.items()
               if len(p)<=max(5,min(100,size*.16))}
    headlines={i:set(_terms(r['title'][:400])) for i,r in records.items()}
    for i in sorted(records):
        doc=terms[i]
        candidates=Counter()
        for word in sorted(doc,key=lambda x:-doc[x]*weights.get(x,0))[:60]:
            if word in weights:
                candidates.update(postings[word])
        ranked=[]
        for j,n in sorted(candidates.items(), key=lambda item:(-item[1],item[0]))[:60]:
            if i==j or n<3:
                continue
            shared=sorted(doc.keys() & terms[j].keys() & weights.keys(),
                          key=lambda x:(-min(doc[x],terms[j][x])*weights[x],x))
            if len({w for w in shared if ' ' not in w}) < 3:
                continue
            strength = sum(min(doc[x],terms[j][x])*weights[x] for x in shared[:16])
            coverage = len(shared) / max(len(doc),len(terms[j]))
            cross=records[i]['project_id']!=records[j]['project_id']
            title_phrase = sum(' ' in x and min(doc[x],terms[j][x])>=3 for x in shared)>=2
            raw = .65*strength/(14*(1+log(size+1)))+.45*coverage+(.1 if title_phrase else 0)
            score = .8+.2*(raw-.8)/(raw+.2) if raw>.8 else raw
            if score < (.50 if cross else .44):
                continue
            # Identical review receipts and timestamps can appear on unrelated work.
            overlap=headlines[i] & headlines[j] & weights.keys()
            if not overlap and len(shared)<7:
                continue
            if cross and not overlap and not any(doc[x]>=5 for x in shared):
                continue
            similar = similarities.get((i,j))
            signals = shared
            duplicate = coverage>=.76 and overlap
            if similar:
                score += (1-score)*.25*similar['score']
                signals = list(dict.fromkeys(similar['signals']+shared))
                duplicate = duplicate or (similar['kind']=='duplicate' and score>=.7 and overlap)
            ranked.append(dict(source_id=i,target_id=j,signals=signals[:4],score=score,
                               kind='duplicate' if duplicate else 'candidate'))
        yield from sorted(ranked,key=lambda x:(-x['score'],x['target_id']))[:limit]
