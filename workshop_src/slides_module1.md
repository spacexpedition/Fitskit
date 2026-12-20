---
marp: true
theme: fitskit
title: Module 1 - Meet a FITS file
paginate: true
---

<!-- _class: title -->
# Meet a FITS file

Module 1 of the fitskit workshop

---

## From photons to numbers

- A telescope focuses starlight onto a **CCD/CMOS sensor**, a grid of pixels.
- Each pixel counts the electrons freed by photons during the exposure.
- The camera turns electrons into **counts (ADU)**: our camera gives 1 ADU per 1.5 electrons.
- Result: a grid of numbers, here 2048 × 2056 for the Hanle camera and 512 × 512 for the practice data.

---

## Why FITS?

- The astronomy standard since **1981**, used by every observatory and space telescope.
- **Self-describing**: a plain-text header says what the numbers mean.
- **Never changes**: a 1981 file still opens today.
- One file can hold several images and tables (**HDUs**).

---

## Inside the file

```
SIMPLE  =                    T / file follows the FITS standard
BITPIX  =                   16 / 16-bit whole numbers
NAXIS1  =                  512 / width
EXPTIME =                 60.0 / exposure time in seconds
END
<binary pixel data ...>
```

80-character **cards**, `END`, then the pixels.

---

## Today's questions

1. What was observed, and through which filter?
2. How long was the exposure, and when did it end?
3. How are the pixels stored (BITPIX)?

Open `01_meet_a_fits_file.ipynb` →
