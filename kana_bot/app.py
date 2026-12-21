import argparse


def main(argv=None):
    parser = argparse.ArgumentParser(prog="kana_bot", description="Kana practice bot")
    ui = parser.add_mutually_exclusive_group()
    ui.add_argument("--cli", action="store_true", help="use the terminal instead of a window")
    ui.add_argument("--web", action="store_true", help="use the browser control panel instead of a window")
    parser.add_argument("--port", type=int, default=8765, help="web panel port (default 8765)")
    parser.add_argument("--no-open", action="store_true", help="don't open the web panel automatically")
    args = parser.parse_args(argv)

    if args.cli:
        from kana_bot.cli import run_cli

        return run_cli()

    if not args.web:
        try:
            from kana_bot.ui.tk_app import run_tk
        except ImportError as e:  # Python built without Tk (e.g. Homebrew without python-tk)
            print(f"Tkinter isn't available ({e}); opening the web control panel instead.")
        else:
            return run_tk()

    from kana_bot.ui.server import run_gui

    run_gui(port=args.port, open_browser=not args.no_open)


if __name__ == "__main__":
    main()
