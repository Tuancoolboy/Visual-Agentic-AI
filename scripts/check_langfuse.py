"""Verify backend-only Langfuse credentials without recording prompts or spending LLM tokens."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.config import Settings
from app.observability import Telemetry


def main():
    settings=Settings()
    telemetry=Telemetry.from_settings(settings)
    if not telemetry.enabled:
        print('Langfuse is disabled or missing project keys. Configure backend/.env using backend/.env.example.')
        return 1
    try:
        if telemetry.client.auth_check():
            print('Langfuse authentication succeeded. Open your project dashboard to review traces and scores.')
            return 0
        print('Langfuse authentication failed. Check the project keys and region URL in backend/.env.')
        return 1
    except Exception:
        print('Could not verify Langfuse. Check project credentials, region URL and network access.')
        return 1
    finally:
        telemetry.shutdown()


if __name__=='__main__': raise SystemExit(main())
