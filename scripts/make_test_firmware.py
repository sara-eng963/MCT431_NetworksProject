"""Build firmware versions for ESP32 B that test wireless updates, without touching the real source.

Works on a copy in .tools/test-firmware. Two of the versions fail on purpose, to show that B goes back
to its previous firmware. Send them only with scripts/validate_firmware_update.py or the operator page.
"""
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".tools/test-firmware"
START = "    static mqtt_benchmark_config_t mqtt;"
VERSIONS = {
    "good": ("1.4.0", ""),
    "crash": ("1.4.1", '    serial_line("{\\"event\\":\\"test_crash\\"}");vTaskDelay(pdMS_TO_TICKS(500));abort();\n'),
    "silent": ("1.4.2", '    serial_line("{\\"event\\":\\"test_never_joins\\"}");while (1) vTaskDelay(1000);\n'),
}


def change(path, old, new):
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise SystemExit(f"{path} has changed; update this script.")
    path.write_text(text.replace(old, new), encoding="utf-8")


def main():
    # The build tools refuse spaces in paths. scripts/build.ps1 makes this alias of the project folder.
    alias = Path.home() / ".codex" / f"mct431-{hashlib.sha256(str(ROOT).encode()).hexdigest()[:8]}"
    if not alias.is_dir():
        raise SystemExit("Run scripts/build.ps1 -Station Inspection_ESP once first.")
    current = (ROOT / "Inspection_ESP/CMakeLists.txt").read_text(encoding="utf-8")
    version = current.split('set(PROJECT_VER "')[1].split('"')[0]
    for name, (number, fault) in VERSIONS.items():
        for part in ("Inspection_ESP", "Production_ESP"):
            shutil.copytree(ROOT / part, WORK / part, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns(".pio", "tests"))
        change(WORK / "Inspection_ESP/CMakeLists.txt", f'PROJECT_VER "{version}"', f'PROJECT_VER "{number}"')
        if fault:
            change(WORK / "Inspection_ESP/main/main.c", START, fault + START)
        subprocess.run([alias / ".venv/Scripts/python.exe", "-m", "platformio", "run", "-s", "-d",
                        alias / ".tools/test-firmware/Inspection_ESP"], check=True,
                       env={**os.environ, "PLATFORMIO_CORE_DIR": str(alias / ".tools/pio")})
        shutil.copy2(WORK / "Inspection_ESP/.pio/build/inspection/firmware.bin", WORK / f"{name}-{number}.bin")
        print(f"{name}: version {number}", flush=True)


if __name__ == "__main__":
    main()
