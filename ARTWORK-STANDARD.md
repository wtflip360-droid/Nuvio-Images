# Nuvio artwork standard

Active artwork is stored in Logos/<collection name>.png and Backgrounds/<collection name>.jpg. Older alternatives are preserved in the Archive subfolders. Collection names are case-sensitive, including spaces and plus signs.

## Fixed logo standard (2026-11-29)
- Trim every completely transparent outside pixel (alpha > 0 bounding box).
- Scale proportionally to 2212 px visible width.
- Center vertically within a 1382 px canvas.
- Add 40 transparent pixels on the left and right; final canvas 2292 × 1382 RGBA PNG.
- If a future logo is too tall to fit at full width, fit it proportionally inside 2212 × 1382 and center it horizontally too. Never crop or stretch.
- Preserve existing artwork colors; opaque image backgrounds are not automatically removed.
- Save as PNG. Upload transparent PNGs to Logos using the collection's exact name. Supported static raster images and SVGs are converted to PNG; animated images are rejected.
- The workflow runs automatically after commits to Logos, records per-file dimensions and hashes in logo-standard.json, and skips already normalized files. It never changes the master canvas dimensions.
- Replacing an existing named PNG updates the artwork at its stable main-branch URL; clients may cache it. A new collection still needs its artwork URLs in the collections JSON.

The previous 2252 × 1382 standard had 20 px side margins; the visible width and height have not changed.
