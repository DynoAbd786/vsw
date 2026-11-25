#!/usr/bin/env bash
# Create or update both conda environments and install this repo into each (no dependencies via pip).
set -euo pipefail
cd "$(dirname "$0")/.."
eval "$(conda shell.bash hook)"

make_env() {  # name file
  if conda env list | awk '{print $1}' | grep -qx "$1"; then
    conda env update -n "$1" -f "$2" --prune
  else
    conda env create -f "$2"
  fi
}

make_env vsw environment.yml
make_env vsw-vmtk environment-vmtk.yml

conda run -n vsw python -m pip install --no-deps "manifold3d==3.5.5"
conda run -n vsw python -m pip install --no-deps -e .
# The VMTK env only needs the vsw_vmtk package importable (python -m vsw_vmtk).
conda run -n vsw-vmtk python -m pip install --no-deps -e .

echo "Done. Check with: conda run -n vsw vsw doctor"
