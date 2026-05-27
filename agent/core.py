from langchain_community.llms import Tongyi
# from langchain_openai import ChatOpenAI
from langchain.chains import LLMChain
from agent.prompt import task_split_prompt
from dotenv import load_dotenv
import os

from database.redis_cache import RedisCache
from tools.data_tool import DataTool
from tools.email_tool import EmailTool
import re

from tools.schedule_tool import ScheduleTool
import hashlib

# 加载环境变量
load_dotenv(override=True)


class TaskSchedulerAgent:
    def __init__(self):
        # 初始化LLM模型
        self.llm = Tongyi(
            model="qwen3.6-plus",
            api_key=os.getenv("DASHSCOPE_API_KEY"),
            # base_url=os.getenv("DASHSCOPE_BASE_URL"),

            temperature=0.3,
            max_tokens=1024
        )
        # 初始化任务拆解链
        self.task_split_chain = task_split_prompt | self.llm

        # 初始化工具
        self.email_tool = EmailTool()
        self.data_tool = DataTool()
        self.schedule_tool = ScheduleTool()
        self.cache = RedisCache()

    def split_task(self, task: str, history: str = "") -> list:
        """
        拆解复杂任务为子任务，并返回排序后的子任务列表
        :param task: 复杂任务（用户输入）
        :param history: 历史对话（上下文）
        :return: 子任务列表（包含优先级、内容、截止时间）
        """
        try:
            cache_key = hashlib.md5(f"{task}_{history}".encode()).hexdigest()
            cached_sub_task = self.cache.get_api_cache(cache_key)

            # 如果缓存存在，直接返回，不调用LLM
            if cached_sub_task is not None:
                print("Redis 缓存命中，直接返回拆解结果")
                return cached_sub_task
            print("无缓存，调用LLM拆解任务")

            # 调用LLM生成子任务
            response = self.task_split_chain.invoke({"task": task, "history": history})
            if hasattr(response, "content"):
                response = response.content
            print(response)
            # 解析LLM输出，转化为列表（处理格式，避免杂乱）
            sub_tasks = []
            lines = response.strip().split("\n")
            for line in lines:
                line = line.strip()
                if not line:
                    continue

                # 正则提取优先级、内容、截止时间（万能匹配）
                tool_match = re.search(r'[（(]([^）)]+)[）)]', line)
                content_match = re.search(r'[：:](.+)', line)

                if not tool_match or not content_match:
                    print(f"⚠️ 跳过非任务行：{line}")
                    continue



                tool = tool_match.group(1).strip()
                content = content_match.group(1).strip()





                sub_tasks.append({
                    "tool": tool,
                    "content": content,

                })
            # 存入Redis缓存
            self.cache.set_api_cache(cache_key, sub_tasks,expire=3600)
            return sub_tasks
        except Exception as e:
            print(f"任务拆解异常：{e}")
            return []



    def execute_sub_task(self,sub_task:dict,last_result=None,task_id:str=None,sub_task_id:str=None,mysql_db=None)->str:
        tool = sub_task["tool"]
        content = sub_task["content"]
        sub_task_id = sub_task["sub_task_id"]




        if last_result:
            content = f"上一步结果{last_result}\n当前任务：{content}"

        if "数据查询工具" in tool:
            data_report,report_path = self.data_tool.query_data(content)
            return data_report + "\n" + f"已将报告存入：{report_path}"

        elif "邮件发送工具" in tool:
            try:
                # 从任务内容里自动解析：邮箱、主题、内容
                # receiver = re.search(r'邮箱[:：]\s*([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)', content)
                # subject = re.search(r'主题[:：]\s*(.*?)(，|,|$)', content)
                # text = re.search(r'内容[:：]\s*(.*)', content)
                # receiver_email = receiver.group(1) if receiver else ""
                # email_subject = subject.group(1).strip() if subject else "无主题"
                # email_content = text.group(1).strip() if text else "详见附件"
                # 1. 提取邮箱（必选）
                receiver = re.search(r'([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)', content)
                receiver_email = receiver.group(1).strip() if receiver else ""

                # 2. 提取主题（容错，匹配不到给默认值）
                email_subject = "无主题"
                subject_patterns = [
                    r'主题[:：]\s*([^\n，。,]*)',
                    r'主题为[“"]([^”"]*)[”"]',
                    r'主题[:：]\s*([^\n]*)'
                ]
                for p in subject_patterns:
                    match = re.search(p, content)
                    if match:
                        email_subject = match.group(1).strip()
                        break

                # 3. 提取正文（容错，匹配不到给默认值）
                email_content = "详见附件"
                text_patterns = [
                    r'内容[:：]\s*([^\n]*)',
                    r'正文[:：]\s*([^\n]*)',
                    r'内容为[“"]([^”"]*)[”"]'
                ]
                for p in text_patterns:
                    match = re.search(p, content)
                    if match:
                        email_content = match.group(1).strip()
                        break

                # 校验
                if not receiver_email:
                    return "❌ 邮件发送失败：未找到收件人邮箱"




                # --------------------------
                # 🔥 关键：从上一步结果里拿文件路径（自动带附件）
                # --------------------------
                if last_result and "已将报告存入：" in last_result:
                    file_path = last_result.split("已将报告存入：")[-1].strip()
                    # 调用你原来的方法：send_email_with_attach
                    self.email_tool.send_email_with_attach(
                        receiver_email=receiver_email,
                        subject=email_subject,
                        content=email_content,
                        file_path=file_path
                    )
                    return f"✅✅ 带附件邮件发送成功！收件人：{receiver_email}，附件：{file_path}"
                else:
                    # 无附件，调用你原来的方法：send_email
                    self.email_tool.send_email(
                        receiver_email=receiver_email,
                        subject=email_subject,
                        content=email_content
                    )
                    return f"✅ 纯文本邮件发送成功！收件人：{receiver_email}"

            except Exception as e:
                return f"❌ 邮件发送失败：{str(e)}"

        elif "日程规划工具" in tool:

            # 删除日程逻辑
            if "删除" in content or "取消" in content:
                print(content)
                if not mysql_db:
                    return "数据库未连接，无法删除"
                # import re
                match = re.search(r'["“](.+?)["”]',content)
                if match:
                    event_title = match.group(1).strip()
                else:
                    event_title = content.replace("删除","").replace("取消","").strip()
                event_id = mysql_db.get_event_id(event_title)
                print(event_id)
                if not event_id:
                    return "未找到相应日程"
                ok,msg = self.schedule_tool.delete_event(event_id)
                return msg

            # 创建日程逻辑
            result,event_id,event_title = self.schedule_tool.run(content)

            print("DEBUG 检查：", sub_task_id, event_id)  # 加这行
            # mysql_db.save_event_id(sub_task_id, event_id)

            # 保存日程ID
            if event_id and sub_task_id and mysql_db:
                mysql_db.save_event_id(sub_task_id,event_id,event_title)
                print(f"日程ID已保存：{sub_task_id} -> {event_id}({event_title})")
            return result




        else:
            return f"不支持工具：{tool}"


    # def run(self,task:str,history:str,task_id:str,mysql_db):
    #     sub_tasks = self.split_task(task,history)
    #     results = []
    #     last_result = None
    #
    #     for idx,sub_task in enumerate(sub_tasks,1):
    #         # 生成子任务ID
    #         sub_task_id = f"{task_id}_{idx}"
    #         res = self.execute_sub_task(sub_task,last_result,sub_task_id,mysql_db)
    #         results.append(res)
    #         last_result = res
    #
    #     return results











# 测试：实例化Agent，验证任务拆解功能
if __name__ == "__main__":
    agent = TaskSchedulerAgent()
    test_task = "查询Q3季度的数据，将查询到的数据导出成Excel，将报表发送给老板（邮箱：boss@example.com,主题：Q3运营数据，内容：详见附件）"
    sub_tasks = agent.split_task(test_task)
    print("拆解后的子任务（按优先级排序）：")
    for i, task in enumerate(sub_tasks, 1):
        print(f"{i}. 调用工具{task['tool']}，完成{task['content']}")

    # test_sub_task = {
    #     "priority":1,
    #     "content":"将报表发送给老板（邮箱：1158892807@qq.com，主题：Q3运营数据，内容：Q3运营数据统计报表详见附件）",
    #     "deadline":"明天18：00"
    # }
    #
    # tool_result = agent.call_tool(test_sub_task)
    # print(tool_result)

    # test_sub_task = {
    #     "priority":1,
    #     "content":"查询Q2的数据",
    #     "deadline":"明天18：00"
    # }
    # res = agent.call_tool(test_sub_task)
    # print(res)

    # sub_task = {
    #     "tool":"邮件发送工具",
    #     "content":"向 1158892807@qq.com 发送主题为“Q3运营数据”、正文内容为“详见附件”的通知邮件，附件为已生成的Q3季度运营报表Excel文件"
    # }
    #
    # agent.execute_sub_task(sub_task)
