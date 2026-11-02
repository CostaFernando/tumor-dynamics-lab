import argparse
import json
import sys
import time
from .forecasting import RunConfiguration
from .runs import RunRepository
from .worker import Worker
from .demo import setup_demo
from .prepared import import_prepared
from .storage import Store


def main():
    parser = argparse.ArgumentParser(description='Local cancer screening research tools')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('demo', help='Initialize the fixed fictional experiment idempotently')
    commands.add_parser('screening-demo', help='Initialize an explicitly fictional screening panel')
    almanac=commands.add_parser('almanac-import', help='Import a local official ALMANAC CSV or ZIP')
    almanac.add_argument('path')
    almanac.add_argument('--cell',action='append')
    almanac.add_argument('--drug',action='append')
    almanac.add_argument('--max-pairs',type=int,default=100)
    campaign=commands.add_parser('campaign',help='Queue a screening campaign using a JSON protocol')
    campaign.add_argument('protocol')
    action=commands.add_parser('campaign-action',help='Inspect, advance, cancel, retry, finalize or export a campaign')
    action.add_argument('identity')
    action.add_argument('action',choices=['inspect','advance','cancel','retry','finalize','export'])
    action.add_argument('--output')
    prepared = commands.add_parser('import', help='Import a versioned prepared local folder')
    prepared.add_argument('folder')
    inspect = commands.add_parser('inspect', help='Inspect a managed immutable snapshot')
    inspect.add_argument('snapshot_id')
    forecast = commands.add_parser('forecast', help='Queue a forecast using one culture and comparable sampling scope')
    forecast.add_argument('--snapshot', required=True)
    forecast.add_argument('--culture', required=True)
    forecast.add_argument('--scope', required=True)
    forecast.add_argument('--cutoff', type=float, required=True)
    forecast.add_argument('--target', type=float, action='append', required=True)
    forecast.add_argument('--method', choices=['last_observed','damped_trend'], default='last_observed')
    run = commands.add_parser('run', help='Reopen a recorded run without recomputing')
    run.add_argument('run_id')
    worker = commands.add_parser('worker', help='Process the persistent local run queue independently of the browser')
    worker.add_argument('--once', action='store_true', help='Process at most one queued attempt and exit')
    args = parser.parse_args()
    try:
        store = Store()
        if args.command in ('screening-demo','almanac-import','campaign','campaign-action'):
            from pathlib import Path
            from .screening import CampaignConfig,CampaignRepository
            from .screening_data import import_almanac,summarize
            from .screening_demo import setup_screening_demo
            repository=CampaignRepository(store)
            if args.command=='screening-demo': print(summarize(setup_screening_demo(store)).model_dump_json(indent=2))
            elif args.command=='almanac-import': print(summarize(import_almanac(args.path,store,cells=args.cell,drugs=args.drug,max_pairs=args.max_pairs)).model_dump_json(indent=2))
            elif args.command=='campaign': print(repository.create(CampaignConfig.model_validate_json(Path(args.protocol).read_text())).model_dump_json(indent=2))
            elif args.action=='export':
                if not args.output: raise ValueError('--output is required for export')
                Path(args.output).write_bytes(repository.export(args.identity))
                print(json.dumps({'output':args.output}))
            else: print((repository.get(args.identity) if args.action=='inspect' else getattr(repository,args.action)(args.identity)).model_dump_json(indent=2))
        elif args.command == 'demo':
            snapshot = setup_demo(store)
            print(json.dumps({'snapshot_id': snapshot.id, 'synthetic': True}))
        elif args.command == 'import':
            snapshot = import_prepared(args.folder, store)
            print(json.dumps({'snapshot_id': snapshot.id, 'synthetic': snapshot.experiment.synthetic}))
        elif args.command == 'forecast':
            configuration = RunConfiguration(snapshot_id=args.snapshot,culture_id=args.culture,scope=args.scope,cutoff=args.cutoff,targets=args.target,method=args.method)
            print(RunRepository(store).enqueue(configuration).model_dump_json(indent=2))
        elif args.command == 'run':
            print(RunRepository(store).get(args.run_id).model_dump_json(indent=2))
        elif args.command == 'worker':
            with Worker(store) as worker:
                while True:
                    identity = worker.process_next()
                    if args.once:
                        print(json.dumps({'processed_run':identity}))
                        break
                    if identity is None:
                        time.sleep(0.25)
        else:
            print(store.get_snapshot(args.snapshot_id).model_dump_json(indent=2))
    except KeyboardInterrupt:
        return 0
    except (ValueError, KeyError, OSError, RuntimeError) as error:
        print(f'Error: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
