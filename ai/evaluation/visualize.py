import nibabel as nib
import numpy as np
from PIL import Image, ImageDraw

from ai.brats import REGION_LABELS


def save_dice_boxplot(rows, output, interpretation):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    by_region = [[row["dice"] for row in rows if row["region"] == region] for region in REGION_LABELS]
    figure = Figure(figsize=(8, 4.6), layout="constrained", facecolor="#f8fafc")
    FigureCanvasAgg(figure)
    axis = figure.subplots()
    boxes = axis.boxplot(by_region, patch_artist=True, widths=0.45, showfliers=False)
    colors = ("#216b8d", "#945037", "#27775e")
    jitter = np.random.default_rng(0)
    for index, (values, color, box) in enumerate(zip(by_region, colors, boxes["boxes"], strict=True), start=1):
        box.set(facecolor=color, alpha=0.2)
        offsets = jitter.uniform(-0.10, 0.10, len(values))
        axis.scatter(index + offsets, values, s=13, zorder=3, color=color, alpha=0.62)
    for median in boxes["medians"]:
        median.set(color="#101828", linewidth=1.6)
    axis.set(
        ylim=(-0.015, 1.015), ylabel="Dice",
        title=f"MSD Task01 holdout · {len(by_region[0])} cases · {interpretation}",
    )
    axis.set_xticks(range(1, 4), ["Whole tumor", "Tumor core", "Enhancing tumor"])
    axis.set_axisbelow(True)
    axis.grid(axis="y", alpha=0.25)
    output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output, dpi=160)


def save_worst_case(image, reference, prediction, case, dice, output, *, interpretation):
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
    draw.text(
        (16, 45), f"FLAIR axial slice {axial} | Largest disagreement | {interpretation}",
        fill="#bbc7d9", font_size=15,
    )
    for x, name, mask in ((16, "Expert reference", truth), (380, "MONAI prediction", predicted)):
        pixels = np.repeat(gray[:, :, None], 3, axis=2)
        inside = mask[:, :, axial].T[::-1]
        pixels[inside] = 0.5 * pixels[inside] + 0.5 * np.asarray([106, 199, 246])
        canvas.paste(Image.fromarray(pixels.astype(np.uint8)).resize((348, 348)), (x, 72))
        draw.text((x, 428), name, fill="white", font_size=16)
    output.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output)


def save_case_review(flair, expert, service, official, title, interpretation, output):
    axial = int(np.count_nonzero((expert != 0) ^ (service != 0), axis=(0, 1)).argmax())
    background = flair[:, :, axial].T[::-1]
    signal = background[background != 0]
    lo, hi = np.percentile(signal, (1, 99)) if signal.size else (0, 1)
    gray = np.clip((background - lo) / max(hi - lo, 1e-6), 0, 1) * 255
    colors = {1: ("Edema", (91, 185, 255)), 2: ("Non-enhancing tumor", (252, 196, 84)),
              3: ("Enhancing tumor", (255, 105, 144))}
    canvas = Image.new("RGB", (1040, 394), "#131a25")
    draw = ImageDraw.Draw(canvas)
    draw.text((16, 13), title, fill="white", font_size=22)
    draw.text(
        (16, 47), f"FLAIR axial slice {axial} | Largest service disagreement | {interpretation}",
        fill="#c4cfdf", font_size=15,
    )
    panels = (("FLAIR", None), ("Expert mask", expert), ("Service prediction", service),
              ("Official bundle prediction", official))
    for index, (name, labels) in enumerate(panels):
        pixels = np.repeat(gray[:, :, None], 3, axis=2)
        if labels is not None:
            section = labels[:, :, axial].T[::-1]
            for label, (_, color) in colors.items():
                region = section == label
                pixels[region] = 0.50 * pixels[region] + 0.50 * np.array(color)
        x = 16 + 256 * index
        canvas.paste(Image.fromarray(pixels.astype(np.uint8)).resize((240, 240)), (x, 74))
        draw.text((x, 322), name, fill="white", font_size=17)
    for index, (name, color) in enumerate(colors.values()):
        x = 16 + 203 * index
        draw.rectangle((x, 363, x + 12, 375), fill=color)
        draw.text((x + 20, 358), name, fill="#d5deeb", font_size=15)
    draw.text((785, 359), "MSD Task01 | CC BY-SA 4.0", fill="#a5b3c7", font_size=13)
    output.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output)
    return axial
