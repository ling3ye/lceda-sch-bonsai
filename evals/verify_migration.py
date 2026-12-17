"""Read-only replay of the dedicated J1, R7, D2 two-page migration."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from migrate import evidence, manifest, fixture
from evidence import verified
from groups import read, require
from paging import compare_project


def replay(folder):
    raw = read(folder/'stable.json')
    verified(raw,fixture()['design'])
    before, req = manifest(raw)
    require(req==read(folder/'request.json'), '迁移清单变化')
    reports = []
    for stage in ('after','reopen'):
        rows = [read(folder/f'{stage}-{page}.json') for page in ('P1','P2')]
        require(rows[1]['target']['page']==read(folder/'page.json')['id'], '目标页身份变化')
        reports.append(compare_project(before,evidence(rows),req))
    require(reports[0]==reports[1], '重开不一致')
    return reports[1]


if __name__=='__main__':
    print(replay(Path(sys.argv[1])))
