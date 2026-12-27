# Krea2 Character Sheet (gg)

Makes a character sheet from one photo: a portrait and full-body views from the front, side and back, in one picture on plain grey. Connect `model`, `positive`, `negative` and `latent` to a KSampler; the `latent` output already has the sheet's size.

**Needs the Krea 2 edit LoRAs**, loaded before this node: [Identity Edit V2](https://huggingface.co/conradlocke/krea2-identity-edit/blob/main/krea2_identity_edit_v2.safetensors) and [General Edit V2](https://huggingface.co/conradlocke/krea2-identity-edit/blob/main/krea2_general_edit_v2.safetensors) at about 0.5 each, or [Identity Edit V1.2](https://huggingface.co/conradlocke/krea2-identity-edit/blob/main/krea2_identity_edit_v1_2.safetensors) at 1.0. Without them only the prompt works properly: reference images come out pasted in, distorted or missing.

## The photo

Use a clear photo with a calm expression and lips closed: an open mouth carries over to the sheet, whatever the prompt says. The face can fill the photo; the body comes from the text.

**mask**: paint over the part to use, and everything else in the photo is hidden. Use it when the photo shows more than one person, or things that shouldn't end up on the sheet. Nothing painted = the whole photo. After a run the node shows the part it used.

**To change the clothes, paint only the head.** Clothes the photo shows tend to stay on, under or over the outfit you describe; hidden by the mask they are gone, and the sheet follows `outfit`. To keep them, paint them too.

## The outfit picture

**outfit_image** (optional): a picture of the clothes, laid out flat, on a mannequin or worn by someone. The sheet dresses the character in them; `outfit` can add what the picture doesn't show, such as trousers and shoes for a jacket on its own. Paint only the head in the photo's `mask`, as above, or the photo's clothes mix in. Several outfit photos can go in as one picture from Stitch Images and Masks; small details hold up best with two or three, since all of them share about one megapixel when the node reads them.

**outfit_mask**: the part of the outfit picture to use. **When someone wears the clothes, paint over the clothes only**: unmasked, that person replaces your character in the full-body views. After a run the node shows the parts it used.

Each connected mask has a small **invert** switch beside its socket. Click it and it reads *inverted*: the part outside the mask is used instead. Use it for a picture with transparency, where Load Image masks the transparent area.

## Fields

- **character**: who it is, in a few words without *a* or *the*: `woman`, `young Viking`.
- **body**: build and height, e.g. `heavyset, big round belly, about 1.75 m tall`. It wins over the build the photo suggests; the portrait keeps the face as it is in the photo. Empty = the model decides.
- **outfit**: every garment with its colour, down to the shoes. With an outfit picture, only what to add to it. Clothes visible in the photo stay on unless you mask them out (see above); anything neither shown nor described is invented, differently for each seed, and can differ between the views.
- **details**: what the photo doesn't show, e.g. `the back of the hair is clipped short and dark`. Small details are not followed on every seed: make a few sheets and pick the one that has them right.
- **views**: the panels from left to right. With three, the full-body figures are about 15% larger and broad bodies have more room. *Portrait, front, back* shows the whole outfit; leaving out the side view also avoids one-sided details ending up on the wrong side. *Head: front, three-quarter, side* makes a head sheet instead (see below).
- **megapixels**: size of the sheet; 1.75 is 1792 × 1024 with four views, 1552 × 1184 with three and 2096 × 880 for a head sheet. 1 to 1.75 works well. You can go higher and the size is used as set, but the number of panels gets unreliable: with four views an extra panel appeared on about one sheet in four at 2, on half at 2.25 and on nearly all at 2.5. Above 1.75 the field reads *megapixels: above max*. For a larger sheet, upscale the finished one instead.
- **multiple**: width and height are rounded to a multiple of this.
- **rebalance**: 0 is off. Any other value applies Conditioning Krea2 Rebalance's default per-layer weights times that value to `positive` and `negative`; about 0.7 to 0.8 with the V2 LoRAs, 1.0 with V1.2.

## Head sheet

With `views` set to *head: front, three-quarter, side* the sheet shows only the head and neck, three times: from the front, turned halfway and in profile.

- `body`, `outfit` and the outfit picture are not used, and the two boxes are dimmed: you can switch between a full sheet and a head sheet without clearing them.
- `details` is used. Keep it to what is on the head, such as make-up, eye colour or the back of the hair: nail polish or rings bring hands into the picture.
- A collar or jacket the photo shows stays on. For bare neck and no clothes, paint only the head in the `mask`, or paint the clothes and invert the mask.
- Keep `megapixels` at 1.75 or below, as for the other views: at 2 a fourth panel can appear, at 2.5 it does every time.
- A head sheet can be the photo for a full sheet, or the `identity` in Krea2 Compose. The result follows the head sheet closely, so pick one with the face and expression you want: a photo with an open mouth, for example, can give a head sheet with the mouth closed, and the full sheet then has it closed too.

## Tips

- If an arm is cut off at the edge, which can happen with very broad bodies, try another seed or three views.
- Check one-sided details such as a tattoo in every view before you use the sheet as a reference: the side view can show them on the wrong side.
- To use the sheet in Krea2 Compose, connect it to `identity` with `head` as the keep text. A head sheet needs no keep text.
