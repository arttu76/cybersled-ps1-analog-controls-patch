# CyberSled (USA) dual analog patch

This repository contains tools that patch the PlayStation game CyberSled (USA, SLUS-00008) for dual stick control. With the patch, a DualShock or Dual Analog controller in analog mode controls the tank with both sticks during gameplay, in both 1-player and 2-player mode. The shoulder buttons fire the weapons. The repository does not contain the game. You must supply your own disc image.

## Controls

The original column shows control type 0, the standard digital pad layout. The patched column applies when the controller is in analog mode.

| Input | Original game | Patched game, analog mode |
|---|---|---|
| D-pad up / down | Move forward / back | Move forward / back |
| D-pad left / right | Strafe left / right | Strafe left / right |
| Left stick up / down | No effect | Move forward / back. The speed follows the stick deflection. |
| Left stick left / right | No effect | Strafe left / right. The speed follows the stick deflection. |
| Right stick left / right | No effect | Turn left / right. The turn rate follows the stick deflection. |
| L1, L2 | Turn left | L1: fire a missile. L2: fire the machine gun. |
| R1, R2 | Turn right | R1: fire the machine gun. R2: fire a missile. |
| X, Triangle (hold) | Fire the machine gun | Fire the machine gun |
| Circle, Square | Fire a missile | Fire a missile |

Each hand has one machine gun button and one missile button. Use R1 and R2 to have the machine gun on the right, or L1 and L2 to have it on the left.

## Important

- Analog mode must be on. On a real DualShock or Dual Analog controller, press the ANALOG button so that the red LED comes on. In an emulator, set the port to an analog controller type with analog mode on. If analog mode is off, the game uses the original controls.
- The control type setting in the game options has no effect in analog mode. The patch sets the control type to 0 on every frame while the controller is in analog mode.
- The patch changes the shared controller routine, so it also applies in menus while analog mode is on. In menus the left stick acts as the D-pad, R1/L2 act as X, and R2/L1 act as Circle.
- The patch also works in 2-player mode. The controller in port 2 controls player 2 in the same way as the port 1 controller controls player 1. Analog mode must be on for each controller separately.
- The D-pad moves at full speed, also in analog mode.
- The current version was tested on a real PlayStation.

## Apply the patch without Python

The file `release/CyberSled (USA) (Track 01) - analog controls.bps` is a BPS patch for Track 01. It contains only the changed bytes, no game data.

1. Make sure that you have the correct disc image. Read `cuebin/readme.txt` for the MD5 checksums. The patcher also refuses a wrong Track 01, because the BPS file contains its CRC32 checksum.
2. Apply the patch to `CyberSled (USA) (Track 01).bin` with one of these patchers:
   - Rom Patcher JS (https://www.marcrobledo.com/RomPatcher.js/) in a web browser, on any operating system.
   - Floating IPS (https://github.com/Alcaro/Flips) on Windows, macOS or Linux.
3. Give the patched file the name `CyberSled (USA) (Track 01).bin`. Put it in a copy of the disc image directory in place of the original Track 01. Keep the `.cue` file and the other 47 tracks unchanged.

The MD5 checksum of the patched Track 01 is `f00ad239b3d65b66527b8d2fd3928247`.

## Build the patched image with Python

You need Python 3.8 or later on Linux, macOS or Windows. The build uses no packages outside the Python standard library.

In the commands below, use `python3` on Linux and macOS, and `py` on Windows.

1. Put the original disc image in `cuebin/`, and make sure that it is correct:

   ```
   python3 tools/check_image.py
   ```

2. Build the patched image:

   ```
   python3 tools/patch.py
   ```

   The script writes these files:

   - `out/`: the patched disc, with the `.cue` file and the 48 `.bin` files. Track 01 contains the patched executable. The other tracks are hard links to the files in `cuebin/`, or copies if the file system does not support hard links.
   - `release/`: the BPS patch.
   - `debugcopies/`: the patched executable (`SLUS_patched.exe`) and a listing of the new code (`cave.lst`). These files are for debugging only and are not needed to run the game. The listing needs the `capstone` package (see "Tools").

3. Run the test:

   ```
   python3 tools/test_patch.py
   ```

4. Load `out/CyberSled (USA).cue` in an emulator, or copy the `out/` files to your PlayStation's disc loader.

The controller must be in analog mode. On a real DualShock, press the ANALOG button so that the red LED comes on. In an emulator, set port 1 (and port 2 for two players) to an analog controller type, for example "DualShock" or "Analog Controller", with analog mode on.

## How the patch works

The game reads the pads with the BIOS `InitPad` function into two 16-byte buffers at `0x8014a554` (port 1) and `0x8014a564` (port 2).
The routine at `0x80034ac8` turns these buffers into an active-low button word at `0x801480c4`. Port 1 uses bits 0-15 and port 2 uses bits 16-31.
The original routine accepts only controller ID `0x41` (digital pad) and `0x23` (NeGcon). It treats any other ID, including `0x73` (analog mode), as "no buttons pressed".

The patch changes the "unknown ID" branch for each port (`0x80034b24` and `0x80034c60`) to a jump into new code at `0x80068b00`.
If the ID is `0x73`, the new code does these steps:

1. It keeps the button bits that the original routine already decoded.
2. It sets the port's control type byte (`0x8011cbb5` or `0x8011cbb6`) to 0. Control type 0 is the standard digital layout.
3. It sets D-pad bits from the left stick, with a dead zone of `0x18` around the center. It also stores a speed scale for each axis, from `0x10` just outside the dead zone to `0x80` (full speed) at a deflection of `0x70`. If the D-pad is pressed, the scale is `0x80`. If the stick is in the dead zone and the D-pad is not pressed, the last scale stays, so the slow-down after you release the stick stays proportional.
4. It releases the L1, L2, R1 and R2 bits. If R1 or L2 is pressed, it sets X (machine gun). If R2 or L1 is pressed, it sets Circle (missile).
5. It sets L1 or R1 from the right stick X axis with pulse-width modulation. A full deflection holds the button on every frame, and a smaller deflection holds it on fewer frames.

In control type 0, the gameplay code at `0x80038234` uses Up and Down to move, Left and Right to strafe, and L1/L2 and R1/R2 to turn. X or Triangle, while held, sets the machine gun flag at `0x801b5712`. Circle or Square, when pressed, sets the missile flag at `0x80122d78`.

The game moves a tank with the function `0x8004415c` (forward and back) or `0x800441bc` (strafe). Both read the speed from offset `0x18` of the tank structure. The patch replaces that load in each function with a call to a helper. The helper multiplies the speed by the player's scale and divides it by `0x80`. The player 1 tank structure is at `0x8014a5b8` and the player 2 tank structure is at `0x8014a668`. The helper does not change the speed of other tanks. The game's own acceleration and slow-down stay as they are.

The new code uses two areas of library pad code that the game never calls:

| Area | Original code | New content |
|---|---|---|
| `0x80068b00`-`0x80068cff` | libetc `PadRead` wrapper | Decoder code, the turn counters and the speed scales |
| `0x80083dac`-`0x80083e3b` | libetc `PadInit` and `PadRead` | The two speed helpers |

`tools/patch.py` also recalculates the EDC and ECC of the changed sectors.
`tools/test_patch.py` runs the patched decoder routine and the speed helpers in a small MIPS interpreter with simulated pad data.

## Tools

| File | Purpose |
|---|---|
| `tools/patch.py` | Builds the patched image in `out/` and the BPS patch in `release/` |
| `tools/test_patch.py` | Tests the patched executable in a MIPS interpreter, and tests the BPS patch |
| `tools/check_image.py` | Checks the disc image in `cuebin/` against `cuebin/checksums.md5` |
| `tools/mips_asm.py` | Small MIPS assembler for the patch code |
| `tools/bps.py` | Creates and applies BPS patches |
| `tools/iso_files.py` | Lists the files on the disc, or extracts one |
| `tools/disasm.py` | Disassembles the original executable |
| `tools/find_calls.py` | Finds `jal` and `j` instructions to an address |
| `tools/find_refs.py` | Finds loads, stores and `addiu` instructions that use an address range |
| `tools/find_bios_calls.py` | Lists the BIOS call stubs |
| `tools/find_andi.py` | Finds `andi` instructions with given masks, for example button tests |
| `tools/game_exe.py` | Shared code that the analysis tools use to load the executable |

`tools/disasm.py` needs the `capstone` package. Install it in a virtual environment:

```
python3 -m venv venv
venv/bin/pip install -r requirements.txt          (Linux, macOS)
venv\Scripts\pip install -r requirements.txt      (Windows)
```

Then run the tools with `venv/bin/python` (Linux, macOS) or `venv\Scripts\python` (Windows). Each tool shows its usage with `--help`. Examples:

```
python3 tools/iso_files.py
venv/bin/python tools/disasm.py 80034ac8 100
python3 tools/find_calls.py 80034ac8
python3 tools/find_refs.py 8014a554 8014a574
python3 tools/find_andi.py 1000 4000
```

The analysis tools read the original executable from `work/SLUS.exe`. If that file does not exist, the tools extract it from Track 01 in `cuebin/`.

## License

The tools in this repository are licensed under the WTFPL, version 2. Read `LICENSE` for the terms. The license does not apply to the game. CyberSled is the property of its owners.
