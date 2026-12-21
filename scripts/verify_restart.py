"""Run explicitly against a local Day100 Compose stack. Creates a disposable QA account."""
from datetime import datetime
from pathlib import Path
from secrets import token_urlsafe
from time import sleep
from zoneinfo import ZoneInfo
import subprocess
import httpx


def verify() -> None:
    root=Path(__file__).resolve().parents[1]
    with httpx.Client(base_url="http://127.0.0.1:8102/api/v1/",timeout=12) as c:
        def post(path:str,**fields) -> dict:
            response=c.post(path,json=fields)
            response.raise_for_status()
            return response.json()["data"]

        def wait_for(rid:int,state:str) -> dict:
            for _ in range(80):
                r=c.get(f"runs/{rid}").raise_for_status().json()["data"]
                if r["status"]==state:
                    return r
                if r["status"]=="FAILED":
                    raise RuntimeError(r["error"])
                sleep(0.6)
            raise TimeoutError(state)

        reg=post("auth/register",name="重启验证",email="restart-"+token_urlsafe(9)+"@example.com",password=token_urlsafe(16))
        c.headers["Authorization"]="Bearer "+reg["token"]
        day=datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
        r=post("goals",title="Java 转型 AI 应用开发",level="Java 三年",direction="编程开发",minutes=60,start=day)
        rid=r["id"]
        before=wait_for(rid,"WAITING_CONFIRMATION")
        assert before["output"]["type"]=="clarify"
        subprocess.run(["docker","compose","restart"],cwd=root,check=True)
        for _ in range(90):
            try:
                if c.get("http://127.0.0.1:8100/health").is_success:
                    break
            except httpx.HTTPError:
                pass
            sleep(1)
        after=wait_for(rid,"WAITING_CONFIRMATION")
        assert before["workflow_id"]==after["workflow_id"]
        assert before["output"]==after["output"]
        post(f"runs/{rid}/resume",answer="独立实现可以部署的 Agent 工作台")
        draft=wait_for(rid,"WAITING_CONFIRMATION")
        assert len(draft["output"]["window"]["limits"])==7
        post(f"runs/{rid}/resume",accept=True,version=0)
        result=wait_for(rid,"SUCCESS")
        board=c.get("goals/"+str(r["goal_id"])).raise_for_status().json()["data"]
        assert board["tasks"] and board["plan"]["number"]==result["output"]["version"]==1
        print("PASS: persisted interrupt, resumed original thread, approved v1, read tasks")


if __name__=="__main__":
    verify()
