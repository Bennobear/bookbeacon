import sys

if getattr(sys, 'frozen', False) or '--gui' in sys.argv:
    from bookbeacon.app import main
else:
    from bookbeacon.main import main

if __name__ == '__main__':
    main()
