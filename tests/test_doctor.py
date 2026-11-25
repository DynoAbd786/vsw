from vsw.doctor import run_doctor


def test_main_env_checks_ok():
    results = run_doctor()
    main = [r for r in results if not r[0].startswith("vmtk")]
    assert main, "doctor returned no main-env checks"
    bad = [r for r in main if not r[1]]
    assert not bad, bad
