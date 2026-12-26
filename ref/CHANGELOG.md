# Changelog

## 0.1.0 beta 17
- **First public release, and a new name: MKReference** (it was called Ref). The Python name is still
  `ref_tool`, so your button, takes, settings and planes carry over.
- **Fixed: the takes column could get too narrow** on systems with a wide font.

## 0.1.0 beta 15
- **Fixed: take cards doubling, and a deleted or other clip's take staying in the list** (Maya 2024).
  Taking a card away failed there, so old cards stayed on screen on top of the new ones.
- **Plane rows ask for the camera first:** [camera] [Constrained | Free] [size]. The camera stays
  picked when you switch between Constrained and Free.
- **Fixed: Redo after undoing Update scene** brought back only some of the planes.
- **Fixed: a new plane could land absurdly far away** when something without a size, like an audio
  node, was selected.
- **Check for updates** looks at the public releases on GitHub when no studio folder is set.
- The installer has **Uninstall**.
- The planes column is never narrower than its rows, so nothing is cut off.
- A licence, a guide for new users and automatic tests.

## 0.1.0 beta 13
- The MKReference button goes on the shelf you have open.

## 0.1.0 beta 12
- New installer: one file to drag in, every build kept, roll back. Check for updates.
