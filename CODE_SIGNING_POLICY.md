# Code signing policy

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by
[SignPath Foundation](https://signpath.org).

## What is signed

Only fitskit's own programs, built by GitHub Actions from this repository
(`.github/workflows/release.yml`): the Windows installer `fitskit-setup-VERSION.exe` and the
programs inside it (`fitskit.exe`, `fitskit-gui.exe`). Nothing built on a personal computer is signed.

## Team roles

- Committers and reviewers: [spacexpedition](https://github.com/spacexpedition)
- Approvers: [spacexpedition](https://github.com/spacexpedition)

Every release is approved by hand before it is signed. Everyone with these roles uses
multi-factor authentication on GitHub and SignPath.

## Privacy

fitskit does not send your images anywhere. It only connects to the internet when you:

- **sign up or sign in**: your name, email and password go to Firebase Authentication (Google),
  which keeps the fitskit accounts; fitskit itself stores only your name and email on your computer;
- **plate solve** a frame: a list of star positions (not the image) goes to astrometry.net, with your own key;
- **look up reference stars**: the field's centre and size go to the VizieR catalogue service;
- **turn on the optional AI helper**: text (header values, numbers, error messages, your question),
  never pixels, goes to the provider you chose (Ollama on your own computer, or Google Gemini with your own key).

None of this happens unless you start it.
