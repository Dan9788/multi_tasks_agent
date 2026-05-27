import redis
import os
from dotenv import load_dotenv
import json

# 加载环境变量
load_dotenv()

class RedisCache:
    def __init__(self):
        """
        初始化Redis连接
        配置从.env文件读取
        """
        self.host = os.getenv("REDIS_HOST","localhost")
        self.port = int(os.getenv("REDIS_PORT","6379"))
        self.password = os.getenv("REDIS_PASSWORD",None)
        self.db = int(os.getenv("REDIS_DB",0))

        # 建立Redis连接（decode_responses=True 自动转字符串，不用手动解码）
        self.client = redis.Redis(
            host=self.host,
            port=self.port,
            password=self.password,
            db=self.db,
            decode_responses=True, # 让Redis返回字符串，而不是二进制字节
            socket_connect_timeout=3, # 如果3秒连不上Redis，就直接报错，不一直卡死等待
        )

        # 测试连接是否正常
        try:
            self.client.ping()
            print("Redis 连接成功")
        except Exception as e:
            print(f"Redis 连接失败：{str(e)}")

    # =============== 缓存任务拆解结果 ================
    def set_task_cache(self,task_id:str,sub_tasks:list,expire:int=3600):
        """
        缓存子任务列表，默认过期时间1小时
        :param task_id: 父任务id
        :param sub_tasks: 子任务列表
        :param expire: 过期时间（秒）
        """
        key = f"task:{task_id}"
        # 列表转json字符串存入Redis
        value = json.dumps(sub_tasks,ensure_ascii=False)
        self.client.setex(key,expire,value)

    # =============== 获取任务缓存 ================
    def get_task_cache(self,task_id:str):
        """
        根据任务id获取缓存的子任务
        :param task_id: 父任务id
        :return: 列表格式/None
        """
        key = f"task:{task_id}"
        data = self.client.get(key)
        if data:
            print("redis 缓存命中：",key)
            return json.loads(data)
        print("redis 无缓存：",key)
        return None

    # =============== 删除任务缓存 ================
    def delete_task_cache(self,task_id:str):
        key = f"task:{task_id}"
        self.client.delete(key)

    # =============== 缓存接口响应（优化速度） ================
    def set_api_cache(self,key:str,data:list,expire:int=60):
        """缓存接口返回结果，减轻LLM压力"""
        value = json.dumps(data,ensure_ascii=False)
        self.client.setex(f"api:{key}",expire,value)

    def get_api_cache(self,key:str):
        data = self.client.get(f"api:{key}")
        if data:
            print("redis API 缓存命中：",key)
            return json.loads(data)
        print("redis API 无缓存：",key)
        return None

    # =============== 关闭连接 ================
    def close(self):
        self.client.close()