---
marp: true
theme: fitskit
title: Module 4 - Calibration
paginate: true
---

<!-- _class: title -->
# Why the camera lies

Module 4: calibration frames

---

## Three things the raw frame hides

| Problem | Seen as | Fixed with |
|---|---|---|
| Electronic offset | every pixel starts at about 380 counts | **bias** frames (0 s) |
| Uneven sensitivity | dark corners, dust rings, a dead column | **flat** frames (even light) |
| Heat | counts that grow with exposure time | **dark** frames (cooled cameras: skip) |

---

## Master frames

- One frame is noisy, so take many and **median-combine** them.
- The median ignores cosmic rays that hit only one frame.
- Noise shrinks roughly as 1/√N, but the fixed pattern stays, and that pattern is what we want.

---

## The recipe

```
calibrated = (science − master bias) ÷ master flat
```

- The master flat is normalised so that its median is 1.
- Pixels with almost no light (flat < 0.05) can't be fixed, so they are marked NaN.

---

## Check your work

- A calibrated sky should be **flat**, with corners as bright as the centre.
- Watch the numbers: bias median ≈ 380, read noise ≈ 9 ADU, flat corners ≈ 0.75.
- Same steps in the app: Tools > Calibration wizard.

Open `04_calibration.ipynb` →
