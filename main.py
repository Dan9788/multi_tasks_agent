import asyncio
import sys
from datetime import datetime

from fastapi import FastAPI, HTTPException,Request
from pydantic import BaseModel
from agent.core import TaskSchedulerAgent
from memory.chroma_memory import ChromaMemory
from database.mysql_db import MysqlDB
import uuid
import traceback
from fastapi.responses import JSONResponse
import logging
import os

# 新增：日志系统
LOG_DIR = "logs"
if not os.path.exists(LOG_DIR):
    os.makedirs(LOG_DIR)

# ✅ 修复语法错误：少了一个 %Y-%m-%d 括号
log_file = os.path.join(LOG_DIR, f"{datetime.now().strftime('%Y-%m-%d')}.log")

# ✅ 修复：basicConfig 在 FastAPI 下失效问题 → 手动配置 logger
logger = logging.getLogger("agent-api")
logger.setLevel(logging.INFO)
logger.handlers.clear()  # 清空重复处理器

formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

# 文件输出
file_handler = logging.FileHandler(log_file, encoding="utf-8")
file_handler.setFormatter(formatter)
logger.addHandler(file_handler)

# 控制台输出
console_handler = logging.StreamHandler()
console_handler.setFormatter(formatter)
logger.addHandler(console_handler)

# 禁止重复传递
logger.propagate = False

# 初始化FastAPI应用
app = FastAPI(title="智能任务调度Agent API",version="1.0.0",debug=True)

@app.middleware("http")
async def catch_exceptions_middleware(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception as e:
        # 控制台会打印完整错误堆栈
        print("=" * 60)
        print("接口真实报错：")
        traceback.print_exc()
        print("=" * 60)
        logger.error(f"全局异常：{str(e)}")
        return JSONResponse(
            status_code=500,
            content={"code":500,"msg": "服务器内部错误", "error": str(e)}
        )

# 初始化各模块
agent = TaskSchedulerAgent()
memory = ChromaMemory()
mysql_db = MysqlDB()

logger.info("AI Agent 服务启动完成!")

# 定义请求模型（用户输入的任务）
class TaskRequest(BaseModel):
    task:str
    user_id:str

class TaskResponseData(BaseModel):
    task_id:str
    sub_tasks:list
    tool_results:list

# 定义响应模型（返回拆解后的子任务和工具调用结果）
class TaskResponse(BaseModel):
    code:int
    msg:str
    data:TaskResponseData

@app.post("/agent/task/split",response_model=TaskResponse,summary="智能拆解复杂任务并自动执行工具")
async def split_task(request: TaskRequest):
    task_id = str(uuid.uuid4())
    user_task = request.task
    user_id = request.user_id

    logger.info(f"任务开始 | task_id={task_id} | user_id={user_id} | task={user_task}")

    try:

        # 获取历史对话记忆
        history = memory.get_memory(request.task)
        logger.info(f"历史记忆加载完成：{len(history) if history else 0}条")
        # 异步执行拆解任务
        sub_tasks = await asyncio.to_thread(agent.split_task,request.task, history)


        if not sub_tasks:
            logger.warning(f"未拆解到子任务：{task_id}")
            return {
                "code":200,
                "msg":"未识别到子任务",
                "data":{
                    "task_id": task_id,
                    "sub_tasks": [],
                    "tool_results": ["未拆解到有效子任务"],
                }
            }

        logger.info(f"拆解完成：共{len(sub_tasks)}个子任务")


        # 异步将子任务存入MySQL
        # for task in sub_tasks:
        #
        #     await asyncio.to_thread(
        #         mysql_db.add_sub_task,
        #         task_id=task_id,
        #         content=task["content"],
        #         tool=task["tool"]
        #     )



        for idx,task in enumerate(sub_tasks,1):
            sub_task_id = f"{task_id}_{idx}"
            await asyncio.to_thread(
                mysql_db.add_sub_task,
                task_id=task_id,
                sub_task_id = sub_task_id,
                content=task["content"],
                tool=task["tool"]
            )

            task["sub_task_id"] = sub_task_id
        # 异步调用工具执行子任务（仅执行可自动执行的子任务）
        tool_results = []
        last_result = None
        for task in sub_tasks:
            sub_task_id = task["sub_task_id"]
            result = await asyncio.to_thread(agent.execute_sub_task,task,last_result,task_id,sub_task_id,mysql_db)
            tool_results.append(result)
            last_result = result
            # 更新任务状态（执行成功/失败）
            status = 2 if "成功" in result else 3
            await asyncio.to_thread(
                mysql_db.update_sub_task_status,
                task_id=task_id,
                content=task["content"],
                status=status
            )

        # 添加对话记忆
        memory.add_memory(request.task,f"已拆解{len(sub_tasks)}个子任务，工具调用结果：{tool_results}")
        logger.info(f"任务全部执行成功！task_id={task_id}")
        # 返回响应
        return {
            "code":200,
            "msg":"任务执行成功",
            "data":{
                "task_id": task_id,
                "sub_tasks": sub_tasks,
                "tool_results": tool_results,
            }
        }
    except Exception as e:
        err_detail = traceback.format_exc()
        logger.error(f"任务执行失败：{err_detail}")
        raise HTTPException(status_code=500, detail=f"任务拆解失败：{str(e)}")

# 健康检查
@app.get('/health',summary="服务健康检查")
async def health():
    return {"code":200,"msg":"服务运行正常","time":datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

# 启动服务 （终端运行：uvicorn main:app --reload）
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app",host="0.0.0.0",port=8000,reload=True)