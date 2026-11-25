# vsw — virtual flow-diverter deployment

Deploys a braided flow diverter into a patient vessel surface on the GPU and writes the vessel and
stent together, a sealed fluid solid, and automatic checks. Rebuild of the FVD sim internship's
virtual stenting work (Paliwal 2016 Virtual Stenting Workflow).

**Research and educational use only. Not for clinical use or diagnosis.**

## Setup

Two conda environments (VMTK only builds against an old VTK that cannot draw native Wayland windows):

```bash
bash scripts/setup_envs.sh
conda run -n vsw vsw doctor
```

Design: `docs/superpowers/specs/2026-11-25-stent-deployment-design.md`.
