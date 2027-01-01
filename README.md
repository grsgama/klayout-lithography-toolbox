# KLayout Lithography Toolbox

[Versão em Português](README_PT.md)

This repository contains the **NIST Lithography & Nanophotonics** and **NIST MEMS & NEMS** PCell libraries based on the *CNST Nanolithography Toolbox*, ported and optimized for Python using KLayout's native API (`pya`).

## Features
*   **166 registered PCells** (156 distinct ones plus 10 alternative names), including Rectangular/Hexagonal/Polar Arrays, Verniers, Fractals, Grating Couplers, Waveguides, Circular Springs, Thermal Actuators, Bolometers, Anchored Flexures, etc.
*   Fully compatible with KLayout (automatically loaded on startup).
*   Portable and easy to distribute.

## Installation

### Linux / macOS (Automated)
You can easily install the package using the included installation script:

1.  Open the terminal in the cloned project directory.
2.  Run the script:
    ```bash
    chmod +x install.sh
    ./install.sh
    ```
3.  Open or restart KLayout. The `NIST_LithoToolbox` and `NIST_MEMS_NEMS` libraries will be available for use in the PCells palette.

### Windows / Others (Manual)
1.  Open the KLayout user directory (typically `C:\Users\<YourUser>\KLayout` or `%APPDATA%\KLayout`).
2.  Create a folder named `salt` if it does not already exist.
3.  Create a folder named `klayout-lithography-toolbox` inside `salt`.
4.  Copy the `grain.xml` file, and the `pymacros` and `python` folders into it.
5.  Open or restart KLayout.

## Using the arrays
`Rectangular_Array`, `Hexagonal_Array` and `Polar_Array` repeat a PCell or cell **from a library**:
*   **PCell or Cell to Array:** its name, e.g. `Ring_Disk`. If empty, a simple shape is drawn.
*   **Library of the Cell to Array:** e.g. `NIST_LithoToolbox` (default), `NIST_MEMS_NEMS` or `Basic`.
*   **Cell Parameters:** optional, e.g. `r_outer=3.5; r_inner=2`. Use a point as the decimal separator, `true`/`false` for options and `5/0` for layers. The names are those in the PCell code; an unknown name shows an error listing the valid ones.

`Hexagonal_Array` has the option **Regular lattice**, on by default, as in the original of NIST: each copy is at Pitch X from its six neighbors. Turned off, the rows are twice as far apart, which was the default up to version 0.15.1. Layouts saved with the option off keep their drawing. Layouts saved before the option existed (versions up to 0.13.0) do not store it, and would change when opened: open and save them once with a version from 0.13.1 to 0.15.1 first. When `Hexagonal_Array` is itself repeated by another array, the rows stay twice as far apart unless the cell parameters have `regular=true`.

Parameters that are not given keep their defaults, and the layer is that of the array. If the cell is not found or a parameter is not valid, an error is shown. To repeat a cell of your own layout, use KLayout's native instance arrays: a library PCell cannot see it.

## The Litho Toolbox menu
KLayout gets a **Litho Toolbox** menu with what the Android app has and KLayout does not, or not as well:
*   **Bar code, QR or Data Matrix** and **Numbered series of codes:** choose a layer in the list first. Each code is a cell, and undo removes it. Start KLayout with `klayout -e`, because the viewer mode cannot edit.
*   **Open Gerber:** one or more files, or a ZIP, with one layer for each file. Use it instead of File > Open: up to 0.30.14 at least, KLayout draws arcs with only 32 sides for a full turn and ignores round holes in rectangular and polygonal pads.
*   **Save as Gerber (.zip):** the cell being shown, with one file for each layer. Labels are not included.

QR and Data Matrix need two small packages (`segno` and `ppf.datamatrix`), which `install.sh` downloads. In a manual installation, KLayout offers to download them the first time. Code 128 and Gerber do not need them.

## Testing PCells locally
You can validate that all PCells compile and generate geometry without errors by running the included validation script (in batch mode):
```bash
klayout -b -r python/test_all_pcells.py
```
The menu is tested inside the program, after `install.sh`:
```bash
klayout -e -rm python/test_menu.py
```

## Repository Structure
*   `grain.xml`: KLayout package metadata.
*   `install.sh`: Fast installation script for Unix-based systems.
*   `pymacros/`: Auto-run macros that load the libraries (`register_library.lym`) and the menu (`litho_menu.lym`) when KLayout starts.
*   `python/`: Implementation of the PCells and drawing helpers (`cnst_extended.py`, `cnst_extended_pcells.py`, `register_library.py`).
*   `python/litho_menu.py`, `litho_barcodes.py`, `litho_gerber.py`: the menu and its tools. The Android app uses the last two.
*   `python/test_all_pcells.py`, `python/test_menu.py`: Validation scripts.

## Original Source & Credits
This project is a direct Python port of the geometric layouts and algorithms from the **CNST Nanolithography Toolbox**, developed and maintained by the *National Institute of Standards and Technology (NIST)*.
*   **Original Source:** [NIST CNST Nanolithography Toolbox](https://www.nist.gov/cnst/co-shared-nanofabrication-project/cnst-nanolithography-toolbox)
*   **Documentation & Reference Code:** The behavior and parameters of the PCells were based on the original Java implementation of the toolbox.

## License
This repository is free software under the [GNU General Public License](LICENSE), version 3 or later. The Android app includes KLayout, which uses that license.

NIST places the original toolbox in the public domain in the United States (17 U.S.C. § 105), without warranty, and asks users to acknowledge it. That does not change: the license above covers this port, not the original. This project is not affiliated with or endorsed by NIST.

## AI Model Used
All code porting, refactoring, geometry bug fixing, duplicate cleaning, automated testing, and repository structuring were created and executed by:
*   **AI Agent:** Antigravity (an autonomous software engineering AI agent designed by the Google DeepMind team).
*   **Underlying LLM:** Gemini 1.5 Pro (Google DeepMind).
