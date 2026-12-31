
import subprocess

def ask_agy(prompt):
    cmd = [
        "agy",
        "--model", "gemini-helium-medium",
        "--print",
        prompt
    ]

    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300
        )

        if res.returncode != 0:
            print("Error:", res.stderr)
            return None

        return res.stdout

    except subprocess.TimeoutExpired:
        print("Agent timed out.")
        return None
    except FileNotFoundError:
        print("agy executable not found.")
        return None


if __name__ == "__main__":
    while True:
        msg = input("\nYou: ")

        if msg.lower() in ["exit", "quit"]:
            break

        out = ask_agy(msg)

        if out:
            print("\nAntigravity:", out)
