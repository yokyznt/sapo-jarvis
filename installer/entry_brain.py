import sys

for stream in (sys.stdout, sys.stderr):
    if stream is not None and hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--whatsapp":
        from sapo.wa_worker import main as whatsapp

        whatsapp(sys.argv[2])
    else:
        from sapo.server import main

        main()
