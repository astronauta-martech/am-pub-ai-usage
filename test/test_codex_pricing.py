"""Financial equivalence: cache and reasoning must never be double-counted."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from codex_usage import equivalent_usd, CodexUsage

def event(model='gpt-6-astra', inp=100000, cached=80000, out=1000):
    return dict(model=model,input_tokens=inp,cached_input_tokens=cached,
                output_tokens=out,reasoning_output_tokens=500,total_tokens=inp+out,
                timestamp='2026-09-05T12:00:00Z')
assert abs(equivalent_usd(event()) - .33) < 1e-9
assert abs(equivalent_usd(event(inp=300000,cached=200000)) - 2.475) < 1e-9
assert equivalent_usd(event(model='codex-auto-review')) is None
summary=CodexUsage._summarize([event(),event(model='unknown')])
assert summary['total_tokens']==202000
assert summary['unpriced_tokens']==101000
assert abs(summary['equivalent_usd']-.33)<1e-9
assert len(summary['by_model'])==2
print('PRICING PASSED')

# O limite vem dos registros do proprio Codex e sobrevive ao reinicio, sem rede
# nem credencial.
import tempfile
with tempfile.TemporaryDirectory() as tmp:
    path = str(Path(tmp) / 'usage.db')
    collector = CodexUsage(path)
    rate = {'limit_id': 'codex', 'limit_name': 'Codex', 'plan_type': 'test',
            'primary': {'used_percent': 12, 'window_minutes': 10080, 'resets_at': 1789213943}}
    from datetime import datetime, timezone
    stamp = datetime.now(timezone.utc).isoformat()
    collector._files['x'] = (0, {'model_provider': 'openai', 'events': [], 'limits': [(stamp, rate)]})
    collector.record_limits(); collector.record_limits()
    assert len(CodexUsage(path).limit_history()) == 1
    assert collector._limits_dos_registros()[0]['primary']['used_percent'] == 12
    import codex_usage
    assert 'urllib' not in open(codex_usage.__file__).read() and 'auth.json' not in open(codex_usage.__file__).read()
print('QUOTA PERSISTENCE PASSED')
