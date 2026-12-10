import argparse
import sys


def main():
    parser = argparse.ArgumentParser(description="Team Activity Monitor Windows client")
    parser.add_argument("--run-agent", action="store_true", help="Run the interactive capture agent")
    parser.add_argument("--enroll", action="store_true", help="Enroll this PC using a pairing token")
    parser.add_argument("--tray", action="store_true", help="Open the system tray status interface")
    args = parser.parse_args()
    if args.enroll:
        from activity_client.enroll import main as enroll_main
        enroll_main()
    elif args.tray:
        from activity_client.tray import main as tray_main
        tray_main()
    elif args.run_agent:
        from activity_client.agent import main as agent_main
        agent_main()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
