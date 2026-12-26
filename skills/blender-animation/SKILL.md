---
name: blender-animation
description: "Builds editable Blender scenes, camera moves, animation and render proofs via the Blender Lab MCP on Windows. Not for: matching an existing sculpt to references (blender-reference-sculpt), CAD drafting or editing a movie timeline."
---

# Blender scenes and motion

- Confirm the session exposes Blender Lab tools. Check the actual executable and extension separately. The server, add-on and Blender have independent versions. Use the official Blender Lab repository to compare releases. A successful tool listing proves only MCP discovery.
- For an open scene, inspect the object summary, units, camera, selection and active mode before editing. Preserve accepted objects. Use a separate collection or versioned copy for experiments. For background work, create an empty file with factory startup and pass its absolute path to a CLI tool. Keep generated code local and inspect it before execution.
- Verify a read on a scratch file before a long job. If the CLI hangs on Windows but Blender opens directly, inspect whether the background subprocess inherited the MCP stdin pipe. A subprocess with stdin set to DEVNULL isolates it. Retest the same call before blaming the model or increasing timeouts.
- Use the MCP's bundled API docs for the actual Blender release. Prefer native scene objects, nondestructive modifiers, constraints and keyframes. Set a physical scale, focal length, exposure, frame rate and color transform explicitly. Check contact, camera clipping and silhouette through motion.
- Test one frame at delivery framing and a short low-resolution motion pass. Save the editable scene separately. Render a numbered sequence outside the short MCP request when needed. Check for missing frames, wrong color, flicker, intersections and jumps before encoding.
- Treat external assets as optional. Verify license, source and permission to download. If no bridge is available use a separate local background Blender process when suitable and state which route worked.
