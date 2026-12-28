import json
import sys

import pytest

from sv2cli import cli, live
from sv2cli.errors import SVError


def run(*args):
    return cli.execute(cli._parser().parse_args(list(map(str, args))))


@pytest.fixture
def score(project, tmp_path):
    track = project.data['tracks'][0]
    track['mainRef']['database'] = {'name':'Example', 'language':'japanese',
                                    'languageOverride':'mandarin', 'phonesetOverride':'xsampa'}
    a, b = track['mainGroup']['notes']
    a.update(lyrics='重', detune=5, attributes={'dF0VbrMod':.3})
    b.update(lyrics='逢', phonemes='f @N')
    path = tmp_path/'song.svp'
    project.save(path)
    return path


def test_match_reading_in_context(score):
    pytest.importorskip('pypinyin')
    args = ['notes',score,'--track','#1','--group','0','--lyric','重']
    assert run(*args,'--fields','lyrics,reading,readingSource','--table')['rows'] == [['重','chong','estimate']]
    view=run(*args,'--context','2','--pronunciation')
    assert view['total']==2 and view['columns'][-1]=='match'
    assert view['rows'][1][-4:]==['f @N','f @N','override',False]
    both=run(*args,'--lyric','逢','--context','1','--fields','note,match','--table')
    assert both['rows']==[[0,True],[1,True]]


def test_note_details_and_no_dictionary_for_overrides(score,monkeypatch,tmp_path):
    monkeypatch.setitem(sys.modules,'pypinyin',None)
    dest=tmp_path/'answer.json'
    run('notes',score,'--note',1,'--pronunciation','-o',dest)
    assert json.loads(dest.read_text('utf8'))['rows'][0][-2:]==['f @N','override']
    view=run('notes',score,'--note',0,'--table','--fields',
             'note,singer,language,phoneset,detune,attr.dF0VbrMod,attr.absent')
    assert view['rows']==[[0,'Example','mandarin','xsampa',5,.3,None]]
    assert run('notes',score,'--group',2,'--pronunciation')['total']==0
    assert run('notes',score,'--lyric','逢','--context',1,'--start','q:1','--fields','note')=={'notes':[{'note':1}]}


@pytest.mark.parametrize('args',[('--context',1),('--note',-1),('--group',-1),
                                 ('--fields','attr.'),('--start','q:2','--end','q:1')])
def test_invalid_filters(score,args):
    with pytest.raises(SVError):
        run('notes',score,*args)


def test_live_index_and_ready(monkeypatch):
    def call(*args):
        return {'ok':True,'result':{'ready':False,'notes':[
            {'lyrics':'a','index':1,'phonemes':''},{'lyrics':'b','index':2,'phonemes':'b'}]}}
    monkeypatch.setattr(live,'call',call)
    args=['live','call','--method','notes.pronunciation','--pronunciation']
    result=run(*args,'--note',2,'--select','result.ready,result.rows')
    assert result=={'result':{'ready':False,'rows':[[2,'b','b',None]]}}
    with pytest.raises(SVError):
        run(*args,'--note',0)
    with pytest.raises(SVError):
        run('live','call','--method','notes.list','--fields','computed')


def test_nested_select_and_batch(score,tmp_path):
    args=['inspect',str(score),'--select','tracks.name,tracks.notes,tracks.missing,noteCount']
    slim={'tracks':[{'name':'Lead','notes':2,'missing':None}],'noteCount':2}
    assert run(*args)==slim
    jobs=tmp_path/'batch.json'
    jobs.write_text(json.dumps([args]),encoding='utf8')
    assert run('batch',jobs,'--select','jobs.result.tracks.notes')=={'jobs':[{'result':{'tracks':[{'notes':2}]}}]}
    assert set(run('recipe-schema','--op','notes.update')['operations'])=={'notes.update'}
    with pytest.raises(SVError):
        run('recipe-schema','--op','typo')


def test_missing_field_does_not_change_success_exit_code(score,capsys):
    assert cli.main(['inspect',str(score),'--select','valid,tracks.name'])==0
    assert json.loads(capsys.readouterr().out)=={'valid':None,'tracks':[{'name':'Lead'}]}


def test_projection_preserves_failure_and_validates_before_write(tmp_path,monkeypatch,capsys):
    out=tmp_path/'never.svp'
    with pytest.raises(SystemExit):
        run('new','-o',out,'--select','tracks,tracks.name')
    assert not out.exists()
    report={'valid':False,'issues':['problem']}
    monkeypatch.setattr(cli,'_execute',lambda args: report)
    assert cli.main(['doctor','--select','name'])==2
    assert json.loads(capsys.readouterr().out)==report
