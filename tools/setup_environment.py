"""Manual/automated environment entry point. Run --help for available actions."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app_config import load_settings
import environment_setup as setup


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('check', 'plan', 'licenses', 'install', 'create', 'commands'))
    parser.add_argument('--config', type=Path, help='Alternate local configuration JSON')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--proxy', help='HTTP CONNECT proxy, e.g. http://127.0.0.1:7890')
    group.add_argument('--direct', action='store_true', help='Ignore environment/system proxy settings')
    parser.add_argument('--accept-licenses', action='store_true', help='Explicitly accept the displayed official package terms')
    parser.add_argument('--no-avd', action='store_true')
    parser.add_argument('--name', default='Basic_API33')
    args = parser.parse_args()
    settings = load_settings(args.config)
    if args.proxy:
        from app_config import validate_proxy
        settings['download_proxy'] = validate_proxy({'mode': 'custom', 'url': args.proxy})
    elif args.direct:
        settings['download_proxy'] = {'mode': 'direct', 'url': ''}
    if args.action == 'check':
        print(json.dumps(setup.inspect_environment(settings), ensure_ascii=False, indent=2))
        print(setup.check_acceleration(settings))
    elif args.action == 'commands':
        print(setup.sdkmanager_commands(settings))
    elif args.action == 'create':
        setup.create_or_keep(settings, args.name)
    else:
        plan = setup.plan_deployment(settings)
        if args.action == 'install':
            setup.deploy(settings, plan, args.accept_licenses, args.name, not args.no_avd)
        elif args.action == 'plan':
            print(json.dumps([{k: v for k, v in item.items() if k != 'licenses'} for item in plan], ensure_ascii=False, indent=2))
        else:
            for name, text in setup.license_texts(plan).items():
                print('\n===== {} =====\n{}'.format(name, text))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (Exception, KeyboardInterrupt) as exc:
        print('部署未完成：' + (str(exc) or '操作已取消'), file=sys.stderr)
        sys.exit(1)
