"""Worker entry: python -I -m vsw_vmtk <request_dir>. Always writes response.json when it can."""
import json
import os
import sys
import traceback


def main(request_dir: str) -> int:
    from vsw_vmtk import jobs

    resp = {"ok": False, "outputs": {}, "info": {}, "error": None, "traceback": None, "versions": {}}
    try:
        import vtk
        resp["versions"]["vtk"] = vtk.vtkVersion.GetVTKVersion()
        with open(os.path.join(request_dir, "request.json")) as f:
            req = json.load(f)
        job = jobs.JOBS.get(req["job"])
        if job is None:
            raise ValueError(f"unknown job {req['job']!r}; known: {sorted(jobs.JOBS)}")
        inputs = {name: jobs.read_vtp(os.path.join(request_dir, fn)) for name, fn in req.get("inputs", {}).items()}
        outputs, info = job(inputs, req.get("params", {}))
        for name, poly in outputs.items():
            fn = f"out_{name}.vtp"
            jobs.write_vtp(poly, os.path.join(request_dir, fn))
            resp["outputs"][name] = fn
        resp["info"] = info
        resp["ok"] = True
    except Exception as e:
        resp["error"] = f"{type(e).__name__}: {e}"
        resp["traceback"] = traceback.format_exc()
    with open(os.path.join(request_dir, "response.json"), "w") as f:
        json.dump(resp, f)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
