"""30 秒示例: AWLG @ m/z 446.24 → 候选杂质表.

运行: python scripts/demo.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof.analyze import analyze  # noqa: E402
from tof.sequence import sequence_mass  # noqa: E402

SEQ = "AWLG"
MZ = 446.24

theo = sequence_mass(SEQ)[1]
result = analyze(theo, MZ, 1, 0.5, sequence=SEQ)
matched = result.matched()
others = sorted((c for c in result.candidates if c not in matched),
                key=lambda c: abs(c.mass_delta))

print(f"{SEQ}: M = {theo:.4f} Da, observed m/z = {MZ} (z=1)")
print(f"{result.matched_count} matched / {len(result.candidates)} candidates\n")
print(f"{'candidate':40} {'dm(Da)':>8}  category")
for c in matched[:10]:
    print(f"{c.name:40} {c.mass_delta:+8.4f}  {c.category}")

print("\nclosest non-matching candidates:")
for c in others[:5]:
    print(f"{c.name:40} {c.mass_delta:+8.4f}  {c.category}")
