from __future__ import annotations

from datetime import datetime,timedelta
from dotenv import load_dotenv
import os
import json
import requests
import re

from openai import OpenAI

load_dotenv()

FEISHU_APP_ID = os.getenv("FEISHU_APP_ID")
FEISHU_APP_SECRET = os.getenv("FEISHU_APP_SECRET")
AUTH_CODE = os.getenv("AUTH_CODE")
USER_ACCESS_TOKEN = os.getenv("USER_ACCESS_TOKEN")

LLM_API_KEY = os.getenv("MOONSHOT_API_KEY")
LLM_BASE_URL = os.getenv("MOONSHOT_BASE_URL")

def save_env(key,value):
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env_path = os.path.join(BASE_DIR,".env")
    lines = []
    if os.path.exists(env_path):
        with open(env_path,"r",encoding="utf-8") as f:
            lines = f.readlines()

    updated = False
    for i in range(len(lines)):
        if lines[i].startswith(f"{key}="):
            lines[i] = f"{key}={value}\n"
            updated = True
            break
    if not updated:
        lines.append(f"{key}={value}\n")

    with open(env_path,"w",encoding="utf-8") as f:
        f.writelines(lines)


class ScheduleTool:
    def __init__(self):
        self.tenant_token = None
        self.user_token = os.getenv("FEISHU_USER_TOKEN","")
        self.refresh_token = os.getenv("FEISHU_REFRESH_TOKEN","")
        self.calendar_id = "primary"

        self._get_tenant_token()

        if not self.refresh_token:
            if not AUTH_CODE:
                print("\n请重新授权：")
                print("打开链接登录：")
                print(f"https://open.feishu.cn/open-apis/authen/v1/index?app_id={FEISHU_APP_ID}&redirect_uri=https://www.baidu.com&scope=calendar:event,calendar:calendar,users:user&state=1")
                print("然后把 code 填到 .env 的 AUTH_CODE= 中")
                exit()
            print("检测到首次运行，开始兑换用户令牌...")
            self._init_first_token()
        print("飞书个人日历 | 自动续期授权 初始化完成")

    # 1. 获取租户Token
    def _get_tenant_token(self):
        url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
        payload = {
            "app_id": FEISHU_APP_ID,
            "app_secret": FEISHU_APP_SECRET,
        }
        res = requests.post(url,json=payload,timeout=10).json()
        self.tenant_token = res.get("tenant_access_token")
        # print(self.tenant_token)

    # 2. 首次：用Code兑换，永久刷新令牌+临时用户令牌
    def _init_first_token(self):
        url = "https://open.feishu.cn/open-apis/authen/v1/access_token"
        headers = {
            "Authorization": f"Bearer {self.tenant_token}",
            "Content-Type": "application/json",
        }
        payload = {
            "grant_type": "authorization_code",
            "code":AUTH_CODE
        }
        res = requests.post(url,json=payload,headers = headers,timeout=10).json()
        data = res.get("data",{})
        self.user_token = data.get("access_token")
        self.refresh_token = data.get("refresh_token")

        save_env("FEISHU_USER_TOKEN",self.user_token)
        save_env("FEISHU_REFRESH_TOKEN",self.refresh_token)
        # print(self.user_token,self.refresh_token)

    # 3. 自动刷新user_access_token
    def refresh_user_token(self):
        url = "https://open.feishu.cn/open-apis/authen/v1/refresh_access_token"
        headers = {
            "Authorization": f"Bearer {self.tenant_token}",
            "Content-Type": "application/json",
        }
        res = requests.post(url,json={
            "grant_type": "refresh_token",
            "refresh_token": self.refresh_token,
        },headers=headers,timeout=10).json()

        data = res.get("data",{})
        if data:
            self.user_token = data["access_token"]
            self.refresh_token = data["refresh_token"]
            save_env("FEISHU_USER_TOKEN",self.user_token)
            save_env("FEISHU_REFRESH_TOKEN",self.refresh_token)

    # 4. LLM 解析日程
    def _parse_task(self,task_text:str)->dict:
        today = datetime.now().strftime("%Y年%m月%d日")
        prompt = f"""
        你是日程提取助手，根据用户子任务，提取日程信息，严格只返回JSON，不要多余内容。
        【重要】今天的日期是：{today}
        字段要求：
        1.title：简短日程标题，10字以内
        2.start_offset_days：数字，几天后安排（根据用户输入的相对时间（下周三、本周四、后天、3天后 等），
        自动计算：目标具体日期、和今天相差几天，只返回数字，严禁多余的文字、解释、换行）
        3.start_hour：开始小时（0-23，默认10）
        4.duration_hour：持续小时，默认1
        
        例子：
        今天是2025-04-26，用户说“下周三开会” → start_offset_days = 7

        子任务内容：
        {task_text}
        """.strip()
        client  = OpenAI(
            api_key = LLM_API_KEY,
            base_url = LLM_BASE_URL,
        )

        completion = client.chat.completions.create(
            model = "kimi-k2.6",
            messages = [{"role":"user","content":prompt}],

        )

        try:
            content = completion.choices[0].message.content
            print(content)
            # content = re.sub(r"```(.*?)```","\1",content,flags=re.DOTALL).strip()
            match = re.search(r'\{.*\}',content,re.DOTALL)
            if match:
                content = match.group(0)
            print(content)
            return json.loads(content)
        except Exception as e:
            print(f"LLM解析异常：{e}")
            return{
                "title":"会议",
                "start_offset_days":7,
                "start_hour":14,
                "duration_hour":1,
            }

    # 5. 调用飞书API创建日程
    def create_event(self,title,start_dt,end_dt,description=""):
        self.refresh_user_token()
        # if not self.user_token:
        #     return False,"用户令牌获取失败"

        url = f"https://open.feishu.cn/open-apis/calendar/v4/calendars/{self.calendar_id}/events"
        headers = {
            "Authorization": f"Bearer {self.user_token}",
            "Content-Type": "application/json",
        }
        payload = {
            "summary":title,
            "description":description,
            "need_notification":True,
            "start_time":{"timestamp":str(int(start_dt.timestamp()))},
            "end_time":{"timestamp":str(int(end_dt.timestamp()))},
        }

        try:
            resp = requests.post(url,json=payload,headers = headers,timeout=15)
            res = resp.json()
            if res["code"] == 0:
                event_id = res["data"]["event"]["event_id"]
                return True,"创建成功",event_id
            else:
                return False,f"飞书API错误：{res}"
        except Exception as e:
            return False,f"请求异常：{e}"

    def delete_event(self,event_id:str):
        """
        根据飞书日程event_id删除日程

        :param event_id 日程id用于删除日程
        :return:
        """
        self.refresh_user_token()

        url = f"https://open.feishu.cn/open-apis/calendar/v4/calendars/{self.calendar_id}/events/{event_id}"
        headers = {
            "Authorization": f"Bearer {self.user_token}",
        }

        try:
            resp = requests.delete(url,headers=headers,timeout=10)
            res = resp.json()
            print("【飞书删除日程返回】",res)
            if res.get("code") == 0:
                return True,"日程删除成功"
            else:
                return False,f"删除失败：{res}"
        except Exception as e:
            return False,f"请求异常：{str(e)}"
    # 5. 一键入口：解析->创建->完成
    def run(self,task_text:str)->str | tuple:
        info = self._parse_task(task_text)
        start_dt = (datetime.now()+timedelta(days=info["start_offset_days"])).replace(
            hour=info["start_hour"],minute=0,second=0,microsecond=0
        )

        end_dt = start_dt + timedelta(hours=info["duration_hour"])

        ok,msg,event_id = self.create_event(info["title"],start_dt,end_dt,task_text)
        if ok:
            result_str =  f"""
            飞书日历创建成功
            标题：{info["title"]}
            时间：{start_dt.strftime("%Y-%m-%d %H:%M")} ~ {end_dt.strftime("%Y-%m-%d %H:%M")}
            状态：已写入你的飞书主日历，手机/电脑端实时可见
            """.strip()
            return result_str,event_id,info["title"]
        else:
            return f"创建失败：{msg}",None,None
if __name__ == "__main__":
    tool = ScheduleTool()
    print(tool.run("下周三下午两点开会"))

