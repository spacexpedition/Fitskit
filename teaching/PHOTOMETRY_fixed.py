"""
PHOTOMETRY_fixed.py: the workshop teaching copy of pranav/PHOTOMETRY.py.

Same steps and function names as the original, so learners can compare the two,
with these fixes (each marked "FIX n" below):

  FIX 1  cosmic_ray_clean() now applies the master bias and master flat before
         removing cosmic rays (in the original those lines were commented out,
         so the *bfc.fits files were never bias- or flat-corrected).
  FIX 2  The photometry time comes from TIME-OBS, falling back to UT; the
         original read only 'UT', which these Hanle files don't have.
  FIX 3  astrometry() writes NAME_wcs.fits and photometry_start() reads
         *_wcs.fits; in the original nothing ever wrote the *wcs.fits files.
  FIX 4  One folder layout everywhere (base_dir/filter_folder/obj_name for
         inputs); the original mixed base/filter/obj and base/obj/filter.
  FIX 5  photometry_start_pixel(pixel_coords=(x, y)) works; the original
         crashed with NameError when coordinates were passed in.
  FIX 6  No API key in the code. astrometry() reads ASTROMETRY_NET_API_KEY from
         the environment (PowerShell: $env:ASTROMETRY_NET_API_KEY = "...").
  FIX 7  Imports updated for photutils 2.x / 3.x (the top-level
         `from photutils import CircularAperture` no longer exists).
  FIX 8  Results go to a separate output folder, never into the raw data folders.
  FIX 9  RA/Dec typed at the prompt are converted to numbers.

Run (from the fitskit folder, with the fitskit venv active):
    pip install ccdproc photutils astroalign astroquery
    python teaching/PHOTOMETRY_fixed.py

The fitskit commands (fitskit bias / flat / calibrate, and later clean, solve,
phot) do the same work; this script is for reading and learning.
"""

import glob
import os

import numpy as np

base_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "pranav")  # D:/FIST/pranav
out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")  # FIX 8

# CCD parameters for cosmic-ray removal, in ADU (camera counts). Change for your camera.
# The original used readnoise=7.5 with gain=1; `fitskit bias` measures about 10 ADU for the
# Hanle SBIG AC4040 frames, so 10 is used here. Too small a value flags ordinary noise as cosmic rays.
GAIN = 1.0       # keep 1: the data stay in ADU
READNOISE = 10.0  # ADU
MIN_FLAT = 0.05  # flat pixels below this have no signal (the 8 dark columns at the right edge)


def _files(folder, pattern="*.fits"):
    """Sorted FITS files in a folder, skipping files this script made."""
    made = ("masterbias", "masterflat", "bfc", "_wcs", "_aligned")
    return [f for f in sorted(glob.glob(os.path.join(folder, pattern)))
            if pattern != "*.fits" or not any(m in os.path.basename(f) for m in made)]


def _out(*parts):
    path = os.path.join(out_dir, *parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def get_exposure(files):
    """Print and return the exposure time of the first frame."""
    from astropy.io import fits

    exposure = fits.getheader(files[0])["EXPTIME"]
    print("Exposure is:", exposure)
    return exposure


def create_master_bias(base_dir, filter_folder):
    """Sigma-clipped average of all bias frames -> output/masterbias.fits."""
    import ccdproc
    from astropy.stats import mad_std

    bias_files = _files(os.path.join(base_dir, filter_folder, "Bias"))
    biaslist = [ccdproc.fits_ccddata_reader(f, unit="adu") for f in bias_files]
    masterbias = ccdproc.combine(biaslist, method="average", sigma_clip=True,
                                 sigma_clip_low_thresh=3, sigma_clip_high_thresh=3,
                                 sigma_clip_func=np.ma.median, sigma_clip_dev_func=mad_std,
                                 mem_limit=1e9)
    path = _out("masterbias.fits")
    masterbias.write(path, overwrite=True)
    print(f"Masterbias from {len(bias_files)} frames: mean {np.mean(masterbias.data):.2f}, "
          f"median {np.median(masterbias.data):.2f}")
    return path


def create_master_flat(base_dir, filter_folder):
    """Bias-subtract each flat, scale to equal median, median-combine -> output/masterflat.fits."""
    import ccdproc
    from astropy.stats import mad_std

    mbias = ccdproc.CCDData.read(_out("masterbias.fits"), unit="adu")
    flatlist = [ccdproc.subtract_bias(ccdproc.fits_ccddata_reader(f, unit="adu"), mbias)
                for f in _files(os.path.join(base_dir, filter_folder, "Flat"))]

    def inv_median(a):
        return 1 / np.median(a)

    masterflat = ccdproc.combine(flatlist, method="median", scale=inv_median, sigma_clip=True,
                                 sigma_clip_low_thresh=3, sigma_clip_high_thresh=3,
                                 sigma_clip_func=np.ma.median, sigma_clip_dev_func=mad_std,
                                 mem_limit=1e9)
    path = _out("masterflat.fits")
    masterflat.write(path, overwrite=True)
    print(f"Masterflat from {len(flatlist)} frames: mean {np.mean(masterflat.data):.4f}, "
          f"median {np.median(masterflat.data):.4f}")
    return path


def cosmic_ray_clean(base_dir, filter_folder, obj_name):
    """Bias-subtract, flat-correct and remove cosmic rays -> output/obj_name/NAMEbfc.fits."""
    import ccdproc
    from astropy.io import fits

    mbias = ccdproc.CCDData.read(_out("masterbias.fits"), unit="adu")
    mflat = ccdproc.CCDData.read(_out("masterflat.fits"), unit="adu")
    written = []
    for i, f in enumerate(_files(os.path.join(base_dir, filter_folder, obj_name))):
        print(f)
        image = ccdproc.fits_ccddata_reader(f, unit="adu")
        header = fits.getheader(f, 0)

        # FIX 1: these two steps were commented out in the original
        bias_subtracted = ccdproc.subtract_bias(image, mbias)
        flat_corrected = ccdproc.flat_correct(bias_subtracted, mflat)
        dead = mflat.data < MIN_FLAT * np.mean(mflat.data)  # dividing by ~0 makes huge fake "cosmic rays"
        flat_corrected.mask = dead

        cr_cleaned = ccdproc.cosmicray_lacosmic(flat_corrected, sigclip=4.5, sigfrac=0.3, objlim=5.0,
                                                gain=GAIN, readnoise=READNOISE, niter=4,
                                                cleantype="meanmask", fsmode="median", psfmodel="gauss",
                                                psffwhm=2.5, psfsize=7, psfbeta=4.765, verbose=False,
                                                gain_apply=False)
        name = os.path.basename(f).replace(".fits", "")
        path = _out(obj_name, name + "bfc.fits")
        header["HISTORY"] = "bias subtracted, flat corrected, cosmic rays removed (PHOTOMETRY_fixed.py)"
        for key in ("BZERO", "BSCALE"):
            header.remove(key, ignore_missing=True)
        clean = np.asarray(cr_cleaned.data, dtype=np.float32)
        clean[dead] = np.nan
        fits.writeto(path, clean, header, overwrite=True)
        # Note: hot pixels (single bright pixels from dark current) are flagged too, so on a 60 s
        # frame expect tens of thousands of flagged pixels, not just real cosmic-ray hits.
        flagged = int((cr_cleaned.mask & ~dead).sum())
        print(f"Image no-{i} cleaned: {flagged} cosmic-ray / hot pixels replaced -> {path}")
        written.append(path)
    return written


def astrometry(base_dir, filter_folder, obj_name):
    """Plate-solve each *bfc.fits with astrometry.net -> NAMEbfc_wcs.fits (FIX 3, FIX 6)."""
    from astropy.io import fits
    from astroquery.astrometry_net import AstrometryNet

    key = os.environ.get("ASTROMETRY_NET_API_KEY")
    if not key:
        raise SystemExit("Set your own astrometry.net API key first, e.g. in PowerShell:\n"
                         '  $env:ASTROMETRY_NET_API_KEY = "your-key"   (get one free at nova.astrometry.net)')
    ast = AstrometryNet()
    ast.api_key = key

    for file_path in sorted(glob.glob(_out(obj_name, "*bfc.fits"))):
        data, header = fits.getdata(file_path, header=True)
        try:
            wcs_header = ast.solve_from_image(file_path, force_image_upload=True)
        except Exception as e:
            print(f"Astrometry failed for {file_path}: {e}")
            continue
        if not wcs_header:
            print(f"No solution for {file_path}")
            continue
        out = file_path.replace(".fits", "_wcs.fits")
        fits.writeto(out, data, header + wcs_header, overwrite=True)
        print(f"Astrometry completed: {out}")


def image_alignment(base_dir, filter_folder, obj_name):
    """Align every cleaned frame to the first one (FIX 4: same folder as everything else)."""
    import astroalign as aa
    from astropy.io import fits

    cl_files = sorted(glob.glob(_out(obj_name, "*bfc.fits")))
    reference = fits.getdata(cl_files[0])
    for i, f in enumerate(cl_files):
        try:
            data, header = fits.getdata(f, header=True)
            aligned, footprint = aa.register(np.nan_to_num(data), np.nan_to_num(reference))
            out = f.replace(".fits", "_aligned.fits")
            fits.writeto(out, aligned, header, overwrite=True)
            print(f"No. {i} alignment done: {out}")
        except Exception as e:
            print(f"Alignment failed for {f}: {e}; skipping")


def _obs_time(header):
    """FIX 2: DATE-OBS plus TIME-OBS (or UT), as an astropy Time."""
    from astropy.time import Time

    date = str(header["DATE-OBS"]).strip()
    if "T" in date:
        return Time(date, format="isot", scale="utc")
    clock = header.get("TIME-OBS", header.get("UT"))
    if clock is None:
        print("No TIME-OBS or UT in the header: using midnight of DATE-OBS")
        return Time(date, format="iso", scale="utc")
    return Time(f"{date}T{str(clock).strip()}", format="isot", scale="utc")


def _measure(data, header, x, y, fwhm=5.0, show_plots=False):
    """Aperture photometry of one star at pixel (x, y). Returns (mag, mag_err) per second."""
    from astropy.stats import SigmaClip, sigma_clipped_stats
    from photutils.aperture import CircularAnnulus, CircularAperture, aperture_photometry  # FIX 7
    from photutils.background import Background2D, SExtractorBackground

    exposure = header["EXPTIME"]
    data = np.nan_to_num(np.asarray(data, dtype=float), nan=float(np.nanmedian(data)))
    bkg = Background2D(data, (10, 10), filter_size=(3, 3), sigma_clip=SigmaClip(sigma=3, maxiters=10),
                       bkg_estimator=SExtractorBackground())
    back = bkg.background
    print("Median background is", np.median(back))

    aperture = CircularAperture((x, y), r=2 * fwhm)
    annulus = CircularAnnulus((x, y), r_in=2 * fwhm + 2, r_out=2 * fwhm + 4)

    if show_plots:
        import matplotlib.pyplot as plt
        mean, median, std = sigma_clipped_stats(data, sigma=3.0, maxiters=20)
        plt.figure(figsize=(8, 8))
        plt.imshow(data, cmap="gray", origin="lower", vmin=mean - 4 * std, vmax=mean + 4 * std)
        aperture.plot(color="red")
        annulus.plot(color="green")
        plt.show()

    error = 0.1 * np.abs(data)  # simple 10% error model, as in the original (phase 3 uses the real noise)
    phot = aperture_photometry(data - back, aperture, error=error)
    ring = aperture_photometry(data - back, annulus)
    bkg_mean = ring["aperture_sum"][0] / annulus.area
    flux = phot["aperture_sum"][0] - bkg_mean * aperture.area
    if flux <= 0:
        raise ValueError(f"no star at x={x:.1f}, y={y:.1f}: background-subtracted flux is {flux:.1f}")
    mag = -2.5 * np.log10(flux / exposure)
    mag_err = 1.0857 * phot["aperture_sum_err"][0] / flux
    return float(mag), float(mag_err)


def photometry_start(base_dir, filter_folder, obj_name, ra=None, dec=None, show_plots=True):
    """Photometry at a sky position (degrees) on every plate-solved frame (*_wcs.fits)."""
    from astropy import units as u
    from astropy.coordinates import SkyCoord
    from astropy.io import fits
    from astropy.table import Table
    from astropy.wcs import WCS

    file_paths = sorted(glob.glob(_out(obj_name, "*_wcs.fits")))  # FIX 3
    if not file_paths:
        raise SystemExit("No *_wcs.fits files: run astrometry() first, or use photometry_start_pixel().")
    if ra is None:
        ra = input("Enter RA in degrees (e.g., 123.456): ")
    if dec is None:
        dec = input("Enter Dec in degrees (e.g., -12.345): ")
    c = SkyCoord(ra=float(ra) * u.deg, dec=float(dec) * u.deg)  # FIX 9

    table = Table(names=("mag", "mag_err", "mjd"), dtype=("f8", "f8", "f8"))
    for f in file_paths:
        data, header = fits.getdata(f, header=True)
        x, y = WCS(header).world_to_pixel(c)
        mag, err = _measure(data, header, float(x), float(y), show_plots=show_plots)
        table.add_row([mag, err, _obs_time(header).mjd])
    path = _out(obj_name, "refH_magnitudes.csv")  # FIX 4
    table.write(path, format="csv", overwrite=True)
    print(table)
    return list(table["mag"]), list(table["mag_err"])


def photometry_start_pixel(base_dir, filter_folder, obj_name, pixel_coords=None, show_plots=True):
    """Photometry at a pixel position on every cleaned frame (*bfc.fits)."""
    from astropy.io import fits
    from astropy.table import Table

    file_paths = sorted(glob.glob(_out(obj_name, "*bfc.fits")))
    if pixel_coords is None:
        x = float(input("Enter X pixel coordinate: "))
        y = float(input("Enter Y pixel coordinate: "))
    else:
        x, y = map(float, pixel_coords)  # FIX 5
    print(f"Using pixel coordinates: x={x}, y={y}")

    table = Table(names=("mag", "mag_err", "mjd"), dtype=("f8", "f8", "f8"))
    for f in file_paths:
        data, header = fits.getdata(f, header=True)
        mag, err = _measure(data, header, x, y, show_plots=show_plots)
        table.add_row([mag, err, _obs_time(header).mjd])
    path = _out(obj_name, "source_magnitudes.csv")
    table.write(path, format="csv", overwrite=True)
    print(table)
    return list(table["mag"]), list(table["mag_err"])


def main(base_dir, filter_folder, obj_name):
    files = _files(os.path.join(base_dir, filter_folder, obj_name))
    get_exposure(files)
    create_master_bias(base_dir, filter_folder)
    create_master_flat(base_dir, filter_folder)
    cosmic_ray_clean(base_dir, filter_folder, obj_name)
    # astrometry(base_dir, filter_folder, obj_name)       # needs ASTROMETRY_NET_API_KEY and internet
    # image_alignment(base_dir, filter_folder, obj_name)  # needs 2 or more frames
    # photometry_start(base_dir, filter_folder, obj_name, ra=..., dec=...)  # needs *_wcs.fits
    photometry_start_pixel(base_dir, filter_folder, obj_name)


if __name__ == "__main__":
    filter_folder = "Filter"
    obj_name = "Data"  # the original said "Bias" here, which ran photometry on bias frames
    main(base_dir, filter_folder, obj_name)
