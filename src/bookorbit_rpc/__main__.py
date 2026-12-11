import sys

if getattr(sys, 'frozen', False) or '--gui' in sys.argv:
    from bookorbit_rpc.app import main
else:
    from bookorbit_rpc.main import main

if __name__ == '__main__':
    main()
