# ComfyUI workflows

The runnable workflow graphs live in `backend/app/workflows/` (ComfyUI **API format**).
Each one has parameter bindings in `backend/app/services/workflow_builder.py`.

| id        | task           | model         | nodes needed beyond core ComfyUI |
|-----------|----------------|---------------|----------------------------------|
| `ltx_t2v` | text_to_video  | LTX-Video 2B  | none (core LTXV nodes)           |
| `ltx_i2v` | image_to_video | LTX-Video 2B  | none (core `LTXVImgToVideo`)     |

Wan 2.2 and HunyuanVideo are registered but have **no workflow yet**, so they cannot be enabled.
To add one: export the workflow from ComfyUI with "Save (API Format)", drop it in
`backend/app/workflows/<id>.json`, add its bindings and a `workflows` entry in `models.json`,
and list every node class it uses in `required_nodes`. A test checks that the declared nodes
match the graph.
