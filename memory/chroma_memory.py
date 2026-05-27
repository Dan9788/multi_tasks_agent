import time

import chromadb
from chromadb.utils import embedding_functions
from langchain_community.embeddings import DashScopeEmbeddings
import os
from dotenv import load_dotenv

load_dotenv()
os.environ["DASHSCOPE_API_KEY"] = os.getenv("DASHSCOPE_API_KEY")


class ChromaMemory:
    def __init__(self):
        # 初始化Chroma客户端
        self.client = chromadb.PersistentClient(path="./chroma_db",settings=chromadb.Settings(anonymized_telemetry=False))
        # 选择/创建向量集合（用于存储对话历史）
        self.collection = self.client.get_or_create_collection(name="task_agent_memory")
        # 初始化嵌入函数（用于将文本转化为向量，LangChain内置）
        self.embedding_func = DashScopeEmbeddings()

    def add_memory(self,user_input:str,agent_response:str):
        """添加对话记忆（用户输入+Agent响应）"""
        # 拼接对话内容，作为记忆文本
        memory_text = f"用户：{user_input}\nAgent：{agent_response}"
        # 生成唯一ID（用时间戳，避免重复）
        memory_id = str(int(time.time()))
        # 添加到Chroma集合
        self.collection.add(
            documents=[memory_text],
            ids=[memory_id],

        )

    def get_memory(self,user_input:str,top_k:int=3)->str:
        """获取相关历史记忆（根据当前用户输入，匹配最近的3条记忆）"""
        # 检索相关记忆
        results = self.collection.query(
            query_texts=[user_input],
            n_results=top_k,
        )
        # 拼接记忆文本，返回给Agent
        if results["documents"][0]:
            return "\n".join(results["documents"][0])
        else:
            return "无历史对话记录"

# 测试：添加记忆并检索
if __name__ == "__main__":
    memory = ChromaMemory()
    # 添加测试记忆
    memory.add_memory("我要统计Q3运营数据","已拆解为4个子任务，按优先级排序如下：...")
    # 检索相关记忆
    history = memory.get_memory("Q3运营数据")
    print("检索到的历史记忆：",history)