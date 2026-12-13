import nibabel as nib
import numpy as np
from PIL import Image, ImageDraw


def save_worst_case(image, reference, prediction, case, dice, output):
    flair, truth, predicted = (
        np.asarray(nib.as_closest_canonical(item).dataobj) for item in (image, reference, prediction)
    )
    truth, predicted = truth != 0, predicted != 0
    axial = int(np.count_nonzero(truth ^ predicted, axis=(0, 1)).argmax())
    background = flair[:, :, axial].T[::-1]
    signal = background[background != 0]
    lo, hi = np.percentile(signal, (1, 99)) if signal.size else (0, 1)
    gray = np.clip((background - lo) / max(hi - lo, 1e-6), 0, 1) * 255
    canvas = Image.new("RGB", (744, 458), "#111723")
    draw = ImageDraw.Draw(canvas)
    draw.text((16, 15), f"{case} | Lowest observed whole-tumor Dice: {dice:.3f}", fill="white", font_size=20)
    draw.text((16, 45), f"FLAIR axial slice {axial} | Largest disagreement", fill="#bbc7d9", font_size=15)
    for x, name, mask in ((16, "Expert reference", truth), (380, "MONAI prediction", predicted)):
        pixels = np.repeat(gray[:, :, None], 3, axis=2)
        inside = mask[:, :, axial].T[::-1]
        pixels[inside] = 0.5 * pixels[inside] + 0.5 * np.asarray([106, 199, 246])
        canvas.paste(Image.fromarray(pixels.astype(np.uint8)).resize((348, 348)), (x, 72))
        draw.text((x, 428), name, fill="white", font_size=16)
    output.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output)
