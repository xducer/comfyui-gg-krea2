# GG Krea2

Three nodes for Krea 2 in ComfyUI that take reference images and a prompt and hand a KSampler everything it needs. **Krea2 Compose** builds one picture from several images, each with its own role. **Krea2 Edit Prep** edits one picture, or puts a person into a scene. **Krea2 Character Sheet** turns one photo into a sheet with a portrait and front, side and back views. All of them ground the prompt on the images and add them to the model themselves, so no other edit nodes are needed.

> [!IMPORTANT]
> **The nodes need the Krea 2 edit LoRAs**, loaded before the node (see [Requirements](#requirements)). Without them only the prompt works properly: reference images come out pasted in, distorted or missing.
> - [Identity Edit V2](https://huggingface.co/conradlocke/krea2-identity-edit/blob/main/krea2_identity_edit_v2.safetensors) and [General Edit V2](https://huggingface.co/conradlocke/krea2-identity-edit/blob/main/krea2_general_edit_v2.safetensors) at 0.5 each, or
> - [Identity Edit V1.2](https://huggingface.co/conradlocke/krea2-identity-edit/blob/main/krea2_identity_edit_v1_2.safetensors) alone at 1.0.
>
> Put them in `ComfyUI/models/loras/`. The V2 LoRAs are free for personal and non-commercial use; see the [model page](https://huggingface.co/conradlocke/krea2-identity-edit) for commercial terms.
>
> **Optional, for Krea2 Compose's keep fields:** [`sam3.1_multiplex_fp16.safetensors`](https://huggingface.co/Comfy-Org/sam3.1/blob/main/checkpoints/sam3.1_multiplex_fp16.safetensors) in `ComfyUI/models/checkpoints`. Without it, typing what to keep doesn't work; wired masks and everything else do.

## Choose your node

| You want to | Use |
| --- | --- |
| build a picture from several images: a place, a person, an outfit, objects, animals | [Krea2 Compose](docs/compose.md) |
| use only part of an image (the dog, not its forest) | [Krea2 Compose](docs/compose.md) |
| edit one picture (remove, recolour, restyle, change an outfit) | [Krea2 Edit Prep](docs/edit-prep.md) |
| put a person into a scene and keep the scene's layout | [Krea2 Edit Prep](docs/edit-prep.md), or [Krea2 Compose](docs/compose.md) |
| make a character sheet from one photo, for example as a reference for video | [Krea2 Character Sheet](#krea2-character-sheet) |
| join several pictures, or the masked parts of them, into one picture | Stitch Images and Masks |

## Krea2 Compose

![A ComfyUI workflow around Krea2 Compose: six Load Image nodes (a woman with braided pigtails, a grey-haired man, a dog with a red scarf, a white fluffy sofa in an ice landscape, a penthouse room at night and a model in a white t-shirt and red patterned pajamas) feed the scene, identity and four reference rows, with the keep fields set to face, dog, sofa, man, and pajamas, t-shirt. Three Preview Mask nodes show the dog, the sofa and the clothes cut out in white. The result shows the woman, wearing the t-shirt and pajamas, and the man on the white sofa in the penthouse, with the dog in front of them.](assets/readme/compose.png)

*Six images, one picture: the room as the scene, the woman as the identity, and the dog, sofa, man and outfit as references, each cut down to the part named in its keep field.*

Each image gets a row: a `scene` whose layout is kept, an `identity` whose likeness is kept, and up to four references for outfits, objects and animals. Type what to keep from an image (`dog`, `face`, `jacket, jeans`) and the rest of it is hidden, or wire a mask. Every row has its own strength. Identity and reference rows also have keep fields, mask inputs and mask outputs.

[Krea2 Compose guide](docs/compose.md) · [example workflow](example_workflows/Krea2%20Compose.json)

## Krea2 Edit Prep

![Two General Edit V2 results: the dancing man's white shirt and jeans become a black suit with his face, pose and red backdrop kept; the empty stage with a chair in the spotlight comes back with the chair removed and the light unchanged.](assets/readme/general-edit.jpg)

*Krea 2 Turbo with the General Edit V2 LoRA, 9 steps, CFG 1, euler / normal, default node settings. Prompts: "Change his shirt to a black suit." and "Remove the chair."*

Takes zero, one or two images: no image is text-to-image, one is a single-image edit, two put the subject of the second image into the scene of the first. Boosts, positions and masks set how closely each image is followed.

[Krea2 Edit Prep guide](docs/edit-prep.md) · [example workflow](example_workflows/Krea2%20Edit%20Prep.json)

## Krea2 Character Sheet

![A ComfyUI workflow around Krea2 Character Sheet: one Load Image node holds a portrait of a grey-haired man with his head painted as the mask, a second one a flat lay of a navy jacket, a cream cable-knit sweater, rust corduroy trousers and brown shoes. The node shows the head cut out on grey. Its fields say person; slim build; an empty outfit; and red text "GG Krea2" on his back. The result is one picture with four panels of the man in those clothes on grey: a portrait and full-body front, side and back views, with the red text on the back of the jacket.](assets/readme/character-sheet.png)

*One photo, one outfit picture, four views. Only the head is painted in the mask, so the clothes come from the outfit picture.*

![A Krea2 Character Sheet workflow with another subject: a Load Image node holds a portrait of a woman with heavy black eye make-up; a second one has the area around her eyes painted, and an Invert Mask node turns that into a mask of everything else. A Stitch Images node joins two outfit photos, a red and green Christmas outfit with a hooded cape and red platform boots, into one outfit picture. The node shows the face with the eye area hidden in grey. Its fields say person, brown skin; slim/skinny build; a hooded Christmas outfit with red and brown bow knots, thick white faux fur trim and a knitted crop top; and silvery glitter eyeshadow, excessive eyeliner, red nail polish. With views set to portrait, front, side at 2.80 megapixels, the sheet has three panels: a close-up and full-body front and side views of her in that outfit, with silver eyeshadow.](assets/readme/character-sheet-3-views.png)

*Three views, portrait, front and side, at 2.8 MP. The area around her eyes is painted and the mask inverted, so it is left out and the silver eyeshadow comes from `details`; the outfit picture is two photos stitched together.*

Takes one photo and makes a sheet, 1792 × 1024 by default: a portrait and full-body front, side and back views on plain grey. `views` can leave out the side or the back, which makes the figures larger. The layout is built in; you describe the `body`, the `outfit` and any `details` the photo doesn't show. The body follows your text, not the build the photo suggests. If the photo shows more than the character, paint a mask over the part to use; paint only the head to change the clothes. To dress the character in clothes from a picture, connect it to `outfit_image`; if someone wears them, mask the clothes in `outfit_mask`.

Use a photo with a calm expression and lips closed, and describe the outfit down to the shoes: what is neither shown nor described is invented. The node's help panel has a line on each field.

For a sheet of the head alone, set `views` to *head: front, three-quarter, side*: three close-ups of the head and neck, from the front, turned halfway and in profile. `body`, `outfit` and the outfit picture are left out for it, so their boxes are dimmed; `details` still counts, and is best kept to what is on the head.

[example workflow](example_workflows/Krea2%20Character%20Sheet.json)

## Install

Search for **GG Krea2** in ComfyUI Manager, or clone it:

```sh
cd ComfyUI/custom_nodes
git clone https://github.com/xducer/comfyui-gg-krea2.git
```

Restart ComfyUI. The nodes are under **krea2 → gg** as **Krea2 Compose (gg)**, **Krea2 Edit Prep (gg)** and **Krea2 Character Sheet (gg)**. Each has a short built-in reference: select the node and click the info button in the toolbar above it.

## Requirements

The nodes need:

- ComfyUI with Krea 2 support, the Krea 2 model and its VAE.
- The Krea 2 text encoder (Qwen3-VL, with its vision tower) loaded with type `krea2`.
- The edit LoRAs ([model page](https://huggingface.co/conradlocke/krea2-identity-edit)), applied **before** the node, plus any other LoRAs you use. Without them only the prompt works properly: reference images come out pasted in, distorted or missing.
  - [`krea2_identity_edit_v2`](https://huggingface.co/conradlocke/krea2-identity-edit/blob/main/krea2_identity_edit_v2.safetensors) to put a person from one photo into a scene, pose or outfit;
  - [`krea2_general_edit_v2`](https://huggingface.co/conradlocke/krea2-identity-edit/blob/main/krea2_general_edit_v2.safetensors) for instruction edits (remove, recolour, relight, backgrounds, objects, text);
  - [`krea2_identity_edit_v1_2`](https://huggingface.co/conradlocke/krea2-identity-edit/blob/main/krea2_identity_edit_v1_2.safetensors), the older Identity Edit V1.2 LoRA, also works, for edits and text-to-image.

  Both V2 LoRAs at full strength cause severe artifacts; we use 0.5 each.

  Load them with Load LoRA nodes between the model loader and the node, as in the example workflows:

  <img src="assets/readme/edit-loras.png" width="420" alt="Two Load LoRA (model only) nodes, one above the other, titled &quot;Edit LoRA (required): General V2&quot; with krea2_general_edit_v2.safetensors at 0.50 and &quot;Edit LoRA (required): Identity V2&quot; with krea2_identity_edit_v2.safetensors at 0.50.">

Optional, for Krea2 Compose's keep fields only:

- `sam3.1_multiplex_fp16.safetensors` from [Comfy-Org/sam3.1](https://huggingface.co/Comfy-Org/sam3.1) (folder `checkpoints`) in `ComfyUI/models/checkpoints`, with ComfyUI 0.20 or newer. Without it the node says so and everything else works.

The example workflows carry a note with every file name, folder and download page.

## Example workflows

The pack comes with one ready workflow per node. In ComfyUI open **Templates** and look under **comfyui-gg-krea2**, or download a file here and drop it onto the ComfyUI window:

- **[Krea2 Compose](example_workflows/Krea2%20Compose.json)**: a man from a portrait and a dog from a forest photo, each picked out with a keep word, on a beach from the prompt.
- **[Krea2 Edit Prep](example_workflows/Krea2%20Edit%20Prep.json)**: a person from one photo seated on the chair of a stage scene.
- **[Krea2 Character Sheet](example_workflows/Krea2%20Character%20Sheet.json)**: a man from a portrait in the clothes from an outfit picture, as a portrait and from the front and back. Paint his head in the mask editor before you run it.

Each has a note listing the models it uses, where they go and where to download them. ComfyUI does not load a workflow's pictures by itself, so the Load Image nodes start out empty. The images the examples use are in `custom_nodes/comfyui-gg-krea2/example_workflows/input/`: copy them to `ComfyUI/input/` and press R, or pick your own in the Load Image nodes.

## What's new

**0.6.1**

- Krea2 Compose: a mask painted on the identity is now used as painted, like the masks on the references; the rest of the picture is hidden. Before, the node kept the head-and-shoulders box around it. Paint the head with its hair and the shoulders for the best likeness. A keep word on the identity works as before.

**0.7.0**

- Krea2 Character Sheet: a head sheet. A new choice under `views` makes three close-ups of the head and neck: front, three-quarter and profile. It leaves out `body`, `outfit` and the outfit picture.
- New node, Stitch Images and Masks: joins two or more pictures side by side, one under the other or in a grid. A picture with a painted mask is cut out first, so only the masked part is stitched in. Each connected mask has an invert switch. More sockets appear as you connect them, and the node shows the result. The node's help page has the details.
- Every mask input has an invert switch beside its socket, shown while the mask is connected: on Krea2 Compose, Krea2 Edit Prep, Krea2 Character Sheet and the new stitch node. Click it to use what is outside the mask instead.
- Wide and tall input pictures keep more detail. The text encoder used to see each picture at 1024 px on its longest side at most; now it sees up to the pixels of 1024 × 1024 in any shape. Small details of stitched outfit photos, such as shoe straps and trims, come through better. Square pictures are treated as before; with wide or tall ones the same seed gives a slightly different result.

**0.6.0**

- Krea2 Character Sheet: an optional outfit picture. The character wears the clothes from it, laid out flat, on a mannequin or worn by someone else; mask the clothes in `outfit_mask` when someone wears them.
- The Character Sheet example workflow uses an outfit picture.

**0.5.0**

- New node **Krea2 Character Sheet**: make a portrait and full-body views from one photo, with a choice of three or four panels. Describe the body, outfit and details; use a mask to select the part of the photo to keep.
- Size and rebalance controls, a cut-out preview and an example workflow. Requires the Krea 2 edit LoRAs, like the other nodes.
- Krea2 Compose and Krea2 Edit Prep are unchanged.

**0.4.1** (included in 0.5.0)

- Fixed: in the Nodes 2.0 view, making a Krea2 Compose node taller opened a gap between its rows and the prompt.
- The README, guides, help panels and example workflows say up front that the edit LoRAs are required, with download links.
- The example workflows load the LoRAs from `ComfyUI/models/loras/` without a subfolder.

Earlier versions: see [CHANGELOG.md](CHANGELOG.md).

## Feedback

If the nodes are useful to you, a star on [GitHub](https://github.com/xducer/comfyui-gg-krea2) helps others find them. Bug reports and ideas are welcome in the [issues](https://github.com/xducer/comfyui-gg-krea2/issues).

## License

GPL-3.0, see [LICENSE](LICENSE). Versions up to 0.2.1 were Apache-2.0.

`engine.py` is derived from [comfyui-krea2edit](https://github.com/lbouaraba/comfyui-krea2edit) by lbouaraba (commit 13ef60f, Apache-2.0, see [LICENSES/Apache-2.0.txt](LICENSES/Apache-2.0.txt)), whose edit forward is adapted from ComfyUI's Krea 2 model (GPL-3.0). The Rebalance weights are from [Rebalance-Pack](https://github.com/nova452/Rebalance-Pack) by nova452 (Apache-2.0).

This pack contains no model weights. It works with the Identity Edit V1.2 LoRA as well as the V2 LoRAs. The Identity Edit V2 and General Edit V2 LoRAs are free for personal and non-commercial use; commercial use, including selling their outputs, needs a license from their author ([details](https://huggingface.co/conradlocke/krea2-identity-edit)). Krea 2 itself, and the earlier edit LoRAs including Identity Edit V1.2, are under the Krea 2 Community License.
