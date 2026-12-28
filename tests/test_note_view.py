import json
import time
from pathlib import Path

import pytest

from sv2cli import cli, live
from sv2cli.io import write_json
from sv2cli.render import _plugin_notice, summary_progress


def run(*argv):
    return cli.execute(cli._parser().parse_args(list(map(str, argv))))


def test_fields_time_and_pagination(project, tmp_path):
    src = tmp_path / "source.svp"
    project.save(src)
    default = run("notes", src)
    assert default == {"notes": project.notes()}
    columns = "note,lyrics,bar,beat,q,durQ,seconds"
    args = ["notes",src,"--fields",columns,"--table","--limit",1,"--offset",1]
    rows = run(*args)
    assert rows == {"total":2, "columns":columns.split(","), "rows":[[1,"na",1,2,1,1,0.5]]}
    dest = tmp_path / "notes.json"
    assert run(*args,"-o",dest)["notes"] == 1
    assert json.loads(dest.read_text()) == rows
    assert run("notes",src,"--fields","pitch","--limit",0) == {"notes":[],"total":2}
    assert run("notes",src,"--start","q:1","--fields","lyrics") == {"notes":[{"lyrics":"na"}]}


@pytest.mark.parametrize("args", [("--fields","foo"),("--fields","note,note"),("--offset","-1"),("--limit","-2")])
def test_bad_options(project,tmp_path,args,capsys):
    src=tmp_path/"a.svp"
    project.save(src)
    assert cli.main(["notes",str(src),*args]) == 2
    assert "error" in json.loads(capsys.readouterr().err)


def test_estimates_keep_phrase_context(project,tmp_path):
    pytest.importorskip("pypinyin")
    notes=project.data["tracks"][0]["mainGroup"]["notes"]
    notes[0]["lyrics"]="重"
    notes[1]["lyrics"]="逢"
    src=tmp_path/"a.svp"
    project.save(src)
    args=["notes",src,"--fields","reading,readingSource","--table"]
    assert run(*args,"--end","q:1")["rows"] == [["chong","estimate"]]
    notes[0]["phonemes"]="custom"
    notes[1]["lyrics"]="-"
    project.save(src,force=True)
    assert run(*args)["rows"] == [["custom","override"],["-","continuation"]]
    notes[0].update(phonemes="",lyrics="chong")
    project.save(src,force=True)
    assert run(*args)["rows"][0] == ["chong","literal"]


def test_live_columns(monkeypatch):
    def fake(*args):
        return {"ok":True,"result":{"ready":True,"notes":[{"index":1,"lyrics":"la","computed":"l a"}]}}
    monkeypatch.setattr(live,"call",fake)
    r=run("live","call","--method","notes.pronunciation","--fields","lyrics,computed","--table")
    assert r["result"]["rows"]==[["la","l a"]]
    assert r["result"]["ready"]


@pytest.mark.parametrize("phones,ready",[('{"l a","n a"}',True),('{"l a"}',False)])
def test_studio_bridge_alignment(tmp_path,phones,ready):
    lua=pytest.importorskip("lupa").LuaRuntime()
    scripts=tmp_path/"scripts"
    scripts.mkdir()
    config=live.install(scripts,tmp_path/"mail")
    lua.execute("""
        SV={}
        function SV:getProject() return self end
        function SV:getNumTracks() return 1 end
        function SV:getNumGroups() return 1 end
        function SV:getTrack(i) return self end
        function SV:getGroupReference(i) return self end
        function SV:getTarget() return self end
        function SV:getNumNotes() return 2 end
        function SV:getNote(i) return self end
        function SV:getOnset() return 0 end
        function SV:getTimeOffset() return 0 end
        function SV:getDuration() return 99 end
        function SV:getPitch() return 60 end
        function SV:getPitchOffset() return 0 end
        function SV:getLyrics() return "la" end
        function SV:getPhonemes() return "" end
        function SV:setTimeout() end
        function SV:getPhonemesForGroup(r) return """+phones+" end")
    lua.execute(Path(config["script"]).read_text("utf8"))
    box=Path(config["mailbox"])
    write_json(box/"request.json",dict(id="abc",expiresAt=time.time()+20,method="notes.pronunciation",args={}))
    lua.globals().main()
    result=json.loads((box/"response-abc.json").read_text())["result"]
    assert result["ready"] is ready
    assert result["notes"][1].get("computed")==("n a" if ready else None)


def test_summary_and_notice(project,tmp_path,monkeypatch,capsys):
    src=tmp_path/"a.svp"
    project.save(src)
    def fake(*a,**kw):
        assert summary_progress.get()
        return dict(jobId="abc",status="complete",audio=[dict(valid=True,path="01.wav",large="...")])
    monkeypatch.setattr("sv2cli.render.render",fake)
    assert cli.main(["render",str(src),"--summary","--compact","-o","a.wav"])==0
    raw=capsys.readouterr().out
    assert len(raw.splitlines())==1 and "large" not in raw
    assert json.loads(raw)["manifest"]=="a.wav.json"
    assert not summary_progress.get()
    assert "取消" in _plugin_notice()["message"]
