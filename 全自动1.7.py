#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
企微群聊记录导出脚本 - 全自动1.7
新增：完整的个人配置页面（icare认证 + csbi认证 + 查询参数 + AI模型配置）
"""

import requests
import json
import time
import os
import re
import tkinter as tk
from tkinter import scrolledtext, messagebox, ttk
from typing import Dict, List, Any
from openai import OpenAI
import threading
from datetime import datetime, timedelta

# 配置文件路径
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "user_config.json")

# 默认配置（首次使用时的兜底值）
DEFAULT_CONFIG = {
    "icare_cookie": "",
    "icare_authorization": "",
    "csbi_authorization": "",
    "csbi_cookie": "",
    "person_liable": "张法威12928",
    "person_liable_dept_third": "云计算产品服务部",
    "person_liable_dept_fourth": "云计算服务一组",
    "user_code": "12928",
    "deepseek_api_key": "sk-0bf0108aa16848d194a378bda3472c39",
    "deepseek_base_url": "https://api.deepseek.com"
}


def load_user_config() -> Dict[str, str]:
    """从配置文件加载用户配置"""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                config = json.load(f)
            # 补齐缺失的字段
            for key, value in DEFAULT_CONFIG.items():
                if key not in config:
                    config[key] = value
            return config
        except Exception:
            pass
    return DEFAULT_CONFIG.copy()


def save_user_config(config: Dict[str, str]):
    """保存用户配置到配置文件"""
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"保存配置文件失败: {e}")


class QyWeixinChatExporter:
    """企业微信群聊记录导出器"""

    def __init__(self):
        self.base_url = "https://icarenew.atrust.sangfor.com"
        self.csbi_base_url = "https://csbi.atrust.sangfor.com"

        self.headers = {
            "accept": "application/json, text/plain, */*",
            "accept-encoding": "gzip, deflate, br, zstd",
            "accept-language": "zh-CN",
            "client_id": "1755676921",
            "client_name": "icare",
            "content-type": "application/json",
            "lang": "zh-CN",
            "origin": "https://icarenew.atrust.sangfor.com",
            "priority": "u=1, i",
            "referer": "https://icarenew.atrust.sangfor.com/static/page/sys/problemManagementTwo/problemDetail/problemDetail.html",
            "sec-ch-ua": '"Chromium";v="146", "Not-A.Brand";v="24", "Google Chrome";v="146"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"macOS"',
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-origin",
            "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36",
        }

        self.output_dir = "/Users/eden/PycharmProjects/PythonProject1/缓存文件"
        self.timeout = 30

        # 加载用户配置
        self.user_config = load_user_config()
        self.deepseek_api_key = self.user_config.get("deepseek_api_key", DEFAULT_CONFIG["deepseek_api_key"])
        self.deepseek_base_url = self.user_config.get("deepseek_base_url", DEFAULT_CONFIG["deepseek_base_url"])

        self.set_auth_headers()

    # ========== 获取 Question ID 列表 ==========

    def fetch_question_ids(self) -> List[Dict[str, Any]]:
        """从csbi接口获取所有question ID"""
        url = f"{self.csbi_base_url}/api/workbench/groupWorkbench/trackingCaseQuestion/get"

        params = {
            "page": 1,
            "pageSize": 50,
            "personLiableDeptThird": self.user_config.get("person_liable_dept_third", ""),
            "personLiableDeptFourth": self.user_config.get("person_liable_dept_fourth", ""),
            "personLiable": self.user_config.get("person_liable", ""),
            "followUpIsFinishedThatDay": 0
        }

        csbi_auth = self.user_config.get("csbi_authorization", "")
        csbi_cookie = self.user_config.get("csbi_cookie", "")

        if not csbi_auth or not csbi_cookie:
            print("[获取ID列表] 未配置csbi认证信息")
            return []

        merged_headers = {
            "accept": "application/json",
            "accept-language": "zh-CN,zh;q=0.9",
            "authorization": csbi_auth,
            "Cookie": csbi_cookie,
            "priority": "u=1, i",
            "referer": "https://csbi.atrust.sangfor.com/DefaultPages/workbench/personalWorkbench",
            "sec-ch-ua": '"Chromium";v="146", "Not-A.Brand";v="24", "Google Chrome";v="146"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"macOS"',
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-origin",
            "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36"
        }

        try:
            print(f"[获取ID列表] 请求URL: {url}")
            response = requests.get(url, params=params, headers=merged_headers, timeout=self.timeout)
            print(f"[获取ID列表] 响应状态码: {response.status_code}")

            if response.status_code == 200:
                raw_text = response.text[:200]
                if not raw_text or raw_text.startswith("Loading"):
                    print("[获取ID列表] 返回异常，可能认证过期")
                    return []
                result = response.json()
                if result.get("code") == 200:
                    rows = result.get("data", {}).get("rows", [])
                    total = result.get("data", {}).get("total", 0)
                    print(f"[获取ID列表] 成功获取 {len(rows)} 条记录（共 {total} 条）")
                    return rows
            return []
        except Exception as e:
            print(f"[获取ID列表] 异常: {e}")
            return []

    def update_user_config(self, config: Dict[str, str]):
        """更新用户配置并持久化"""
        self.user_config.update(config)
        save_user_config(self.user_config)
        # 实时更新 AI 配置
        if "deepseek_api_key" in config:
            self.deepseek_api_key = config["deepseek_api_key"]
        if "deepseek_base_url" in config:
            self.deepseek_base_url = config["deepseek_base_url"]
        self.set_auth_headers()

    # ========== 录单相关方法 ==========

    def submit_root_cause_progress(self, question_id: str, progress_content: str,
                                   next_plan_time: str = None) -> Dict[str, Any]:
        return self._submit_progress(
            question_id=question_id, progress_content=progress_content,
            next_plan_time=next_plan_time, status_tag_id=74119,
            status_tag_name="待客户提供环境", status=3020, status_name="根因定位"
        )

    def submit_root_cause_internal_progress(self, question_id: str, progress_content: str,
                                            next_plan_time: str = None) -> Dict[str, Any]:
        return self._submit_progress(
            question_id=question_id, progress_content=progress_content,
            next_plan_time=next_plan_time, status_tag_id=74120,
            status_tag_name="内部分析定位中", status=3020, status_name="根因定位"
        )

    def submit_solution_provided_progress(self, question_id: str, progress_content: str,
                                          next_plan_time: str = None) -> Dict[str, Any]:
        return self._submit_progress(
            question_id=question_id, progress_content=progress_content,
            next_plan_time=next_plan_time, status_tag_id=73734,
            status_tag_name="待客户确认实施时间", status=3040, status_name="解决方案已提供"
        )

    def _submit_progress(self, question_id: str, progress_content: str,
                         next_plan_time: str, status_tag_id: int,
                         status_tag_name: str, status: int,
                         status_name: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/sf-icare-question/v2/caseQuestionLog/writeProgressAndOrderOrNextPlan"
        lines = progress_content.strip().split('\n')
        progress_html = ''.join([f"<p>{line}</p>" for line in lines if line.strip()])
        if not next_plan_time:
            next_plan_time = self._get_next_workday()

        headers = self.headers.copy()
        headers["referer"] = f"{self.base_url}/static/page/sys/problemManagementTwo/problemDetail/problemDetail.html?questionId={question_id}"
        import uuid
        trace_id = uuid.uuid4().hex
        span_id = uuid.uuid4().hex[:16]
        headers["traceparent"] = f"00-{trace_id}-{span_id}-01"

        data = {
            "statusTagId": status_tag_id, "statusTagName": status_tag_name,
            "status": status, "statusName": status_name, "sourceType": 0,
            "questionId": question_id, "handleDept": 1, "assistHandlerFinished": "",
            "processContent": progress_html,
            "caseQuestionStatusTagFieldList": [
                {"field": "process_content", "fieldName": "进展内容", "isRequired": True,
                 "requiredWithoutBackend": False, "isCheckSensitiveWord": True,
                 "value": progress_html, "isDynamic": False,
                 "businessImpact": "P1,P2,P3,P4", "dynamicFieldValueList": None},
                {"field": "next_plan_time", "fieldName": "下一步计划时间", "isRequired": True,
                 "requiredWithoutBackend": False, "isCheckSensitiveWord": False,
                 "value": next_plan_time, "isDynamic": False,
                 "businessImpact": "P1,P2,P3,P4", "dynamicFieldValueList": None}
            ]
        }

        try:
            response = requests.post(url, headers=headers, json=data,
                                     params={"sf_request_type": "ajax"}, timeout=self.timeout)
            if response.status_code == 403:
                return {"success": False, "error": "403 Forbidden", "status_code": 403}
            response.raise_for_status()
            result = response.json()
            if result.get("success") or result.get("code") == 0:
                return {"success": True, "data": result}
            else:
                return {"success": False, "error": result.get("msg", "未知错误"), "data": result}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def _get_next_workday(self) -> str:
        """获取下一个工作日（跳过周六日）"""
        tomorrow = datetime.now() + timedelta(days=1)
        while tomorrow.weekday() >= 5:
            tomorrow += timedelta(days=1)
        return tomorrow.strftime("%Y-%m-%d")

    # ========== 原有方法 ==========

    def set_auth_headers(self):
        """设置认证相关的请求头 - 从配置文件读取"""
        icare_cookie = self.user_config.get("icare_cookie", "")
        icare_auth = self.user_config.get("icare_authorization", "")
        user_code = self.user_config.get("user_code", "12928")

        if icare_cookie:
            self.headers["Cookie"] = icare_cookie
        if icare_auth:
            self.headers["authorization"] = icare_auth
        self.headers["csdp-icare-user-code"] = user_code

    def get_group_list(self, question_id: str) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/sf-icare/case/question/qyWeiXin/listQyWeixinGroupByQuestionId"
        params = {"questionId": question_id, "sf_request_type": "ajax"}
        try:
            response = requests.post(url, params=params, headers=self.headers, timeout=self.timeout)
            response.raise_for_status()
            result = response.json()
            if result.get("success") and result.get("code") == 0:
                return result.get("rows", [])
            return []
        except:
            return []

    def get_chat_messages(self, chat_id: str, page: int = 1, page_size: int = 30,
                          msg_type: str = "text", sender: str = "") -> Dict[str, Any]:
        url = f"{self.base_url}/api/sf-icare/case/question/qyWeiXin/listQyWeixinGroupChatByGroupId"
        data = {"chatId": chat_id, "page": page, "pageSize": page_size, "msgType": msg_type}
        if sender:
            data["from"] = sender
        try:
            response = requests.post(url, params={"sf_request_type": "ajax"}, json=data,
                                     headers=self.headers, timeout=self.timeout)
            response.raise_for_status()
            result = response.json()
            if result.get("success") and result.get("code") == 0:
                rows_data = result.get("rows", {})
                total_str = rows_data.get("total")
                try:
                    total = int(total_str) if total_str is not None else 0
                except:
                    total = 0
                return {"total": total, "records": rows_data.get("rows", [])}
            return {}
        except:
            return {}

    def get_all_messages_for_group(self, chat_id: str, group_name: str) -> List[Dict[str, Any]]:
        all_messages = []
        page = 1
        print(f"正在获取群聊 '{group_name}' 的所有消息...")
        data = self.get_chat_messages(chat_id=chat_id, page=page, page_size=30, msg_type="text", sender="")
        if data and data.get("total") == 0:
            data = self.get_chat_messages(chat_id=chat_id, page=page, page_size=30, msg_type="", sender="")
        if not data or data.get("total", 0) == 0:
            return []
        total_records = data.get("total", 0)
        records = data.get("records", [])
        all_messages.extend(records)
        while len(all_messages) < total_records:
            page += 1
            data = self.get_chat_messages(chat_id=chat_id, page=page, page_size=30, msg_type="text", sender="")
            if not data:
                break
            records = data.get("records", [])
            if not records:
                break
            all_messages.extend(records)
            time.sleep(0.2)
        return all_messages

    def format_message(self, msg: Dict[str, Any], index: int) -> str:
        sender = msg.get("rfromName") or msg.get("r_from_name") or msg.get("rfrom", "未知用户")
        msg_time = msg.get("msg_dt", "")
        text_content = msg.get("text", "")
        try:
            if text_content:
                text_data = json.loads(text_content)
                content = text_data.get("content", text_content)
            else:
                content = ""
        except:
            content = text_content
        return f"【{index}】\n发送者: {sender}\n时间: {msg_time}\n内容: {content}\n"

    def export_to_file(self, question_id: str, all_chat_data: List[Dict[str, Any]]):
        output_path = os.path.join(self.output_dir, f"{question_id}.txt")
        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(f"问题ID: {question_id}\n导出时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n" + "=" * 80 + "\n")
                for group_info in all_chat_data:
                    group_name = group_info.get("groupName", "未知群聊")
                    messages = group_info.get("messages", [])
                    f.write(f"\n## 群聊: {group_name}\n## 消息数量: {len(messages)}\n" + "-" * 50 + "\n")
                    for i, msg in enumerate(messages, 1):
                        f.write(self.format_message(msg, i) + "-" * 40 + "\n")
            print(f"\n导出完成！文件保存在: {output_path}")
            return output_path
        except Exception as e:
            print(f"导出文件失败: {e}")
            return None

    def run(self, question_id: str, callback=None):
        print(f"开始导出问题 {question_id} 的企微群聊记录...")
        group_list = self.get_group_list(question_id)
        if not group_list:
            if callback:
                callback(None, "未获取到任何群聊信息")
            return None
        all_chat_data = []
        for group in group_list:
            group_name = group.get("name", group.get("name", "未知群聊"))
            chat_id = group.get("chat_id", group.get("groupId", ""))
            if not chat_id:
                continue
            messages = self.get_all_messages_for_group(chat_id=chat_id, group_name=group_name)
            all_chat_data.append({"groupName": group_name, "chatId": chat_id, "messages": messages})
            time.sleep(0.3)
        output_path = self.export_to_file(question_id, all_chat_data)
        summary = None
        if output_path and any(group['messages'] for group in all_chat_data):
            summary = self.summarize_with_deepseek(output_path)
        if callback:
            callback(output_path, summary)
        return output_path

    def summarize_with_deepseek(self, txt_file_path: str) -> str:
        print("\n开始调用 DeepSeek AI 进行总结...")
        try:
            with open(txt_file_path, 'r', encoding='utf-8') as f:
                chat_content = f.read()
        except:
            return ""
        client = OpenAI(api_key=self.deepseek_api_key, base_url=self.deepseek_base_url)
        system_prompt = """你是一个专业的IT服务进度总结助手。请严格按以下要求工作：
            1. 从群聊记录中提取关键信息
            2. 识别已完成的工作项
            3. 识别计划中的工作项
            4. 推测合理的下一步执行时间（格式：202x-xx-xx）
            5. 保持专业、简洁的语言风格，言辞更像人一点
            6.当读取到上一次的录单总结时，就不需要再往前分析，直接分析上一次录单后至今的进展，结合上一次的进展进行总结
            7.输出下一步计划的时候，输出上次录单到这次录单之间的下一步计划即可。如果期间没有进展，则沿用上一次的下一步计划
            """
        user_prompt = f"""请根据以下IT服务群聊记录，严格按照模板总结工作进度：
    模板格式：
    【当前进度】
    1、xx
    【下一步计划】
    1、xx
    【下一步计划时间】
    (202x-xx-xx)
    【温馨提示】：在服务过程中，您有任何诉求，均可以跟我反馈，我将第一时间回复您；紧急情况，可来电4006306430，反馈工号12928可快速找到我。
    聊天记录：
    {chat_content[:15000]}"""
        try:
            response = client.chat.completions.create(
                model="deepseek-chat",
                messages=[{"role": "system", "content": system_prompt},
                          {"role": "user", "content": user_prompt}],
                temperature=0.3, max_tokens=800, stream=False)
            summary = response.choices[0].message.content
            summary = re.sub(r'^[\s\S]*?(?=【)', '', summary, count=1)
            summary = re.sub(r'^好的[，,]\s*已根据您提供的.*?为您整理出[最]*新的工作进度总结[。]?\s*', '', summary)
            summary = summary.strip()
            summary_path = txt_file_path.replace('.txt', '_AI.txt')
            with open(summary_path, 'w', encoding='utf-8') as f:
                f.write(summary)
            print(f"AI 总结完成！")
            return summary
        except Exception as e:
            print(f"AI 总结失败: {e}")
            return ""


class SettingsDialog:
    """完整个人配置对话框"""

    def __init__(self, parent, exporter: QyWeixinChatExporter):
        self.top = tk.Toplevel(parent)
        self.top.title("个人配置设置")
        self.top.geometry("750x650")
        self.top.resizable(True, True)
        self.top.transient(parent)
        self.top.grab_set()

        self.exporter = exporter
        self.result = False

        screen_width = self.top.winfo_screenwidth()
        screen_height = self.top.winfo_screenheight()
        x = (screen_width - 750) // 2
        y = (screen_height - 650) // 2
        self.top.geometry(f"750x650+{x}+{y}")

        self.setup_ui()

    def setup_ui(self):
        notebook = ttk.Notebook(self.top)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # ====== 第一页：icare 认证 ======
        icare_frame = ttk.Frame(notebook, padding="15")
        notebook.add(icare_frame, text="icare 认证（群聊+录单）")

        ttk.Label(icare_frame, text="icare Authorization (Bearer Token):",
                  font=('Arial', 10, 'bold')).pack(anchor=tk.W)
        self.icare_auth_text = scrolledtext.ScrolledText(icare_frame, wrap=tk.WORD, height=4)
        self.icare_auth_text.pack(fill=tk.X, pady=(0, 10))
        self.icare_auth_text.insert('1.0', self.exporter.user_config.get("icare_authorization", ""))

        ttk.Label(icare_frame, text="icare Cookie:",
                  font=('Arial', 10, 'bold')).pack(anchor=tk.W)
        self.icare_cookie_text = scrolledtext.ScrolledText(icare_frame, wrap=tk.WORD, height=4)
        self.icare_cookie_text.pack(fill=tk.X, pady=(0, 10))
        self.icare_cookie_text.insert('1.0', self.exporter.user_config.get("icare_cookie", ""))

        ttk.Label(icare_frame, text="用户工号 (user_code):",
                  font=('Arial', 10)).pack(anchor=tk.W)
        self.user_code_var = tk.StringVar(value=self.exporter.user_config.get("user_code", "12928"))
        ttk.Entry(icare_frame, textvariable=self.user_code_var, width=20).pack(anchor=tk.W, pady=(0, 10))

        ttk.Label(icare_frame,
                  text="提示：从浏览器 F12 → Network → 找到 icarenew.atrust.sangfor.com 的请求 → 复制 authorization 和 Cookie",
                  foreground='gray', wraplength=650).pack(pady=(5, 0))

        # ====== 第二页：csbi 认证 ======
        csbi_frame = ttk.Frame(notebook, padding="15")
        notebook.add(csbi_frame, text="csbi 认证（ID列表）")

        ttk.Label(csbi_frame, text="csbi Authorization (JWT Token):",
                  font=('Arial', 10, 'bold')).pack(anchor=tk.W)
        self.csbi_auth_text = scrolledtext.ScrolledText(csbi_frame, wrap=tk.WORD, height=4)
        self.csbi_auth_text.pack(fill=tk.X, pady=(0, 10))
        self.csbi_auth_text.insert('1.0', self.exporter.user_config.get("csbi_authorization", ""))

        ttk.Label(csbi_frame, text="csbi Cookie:",
                  font=('Arial', 10, 'bold')).pack(anchor=tk.W)
        self.csbi_cookie_text = scrolledtext.ScrolledText(csbi_frame, wrap=tk.WORD, height=4)
        self.csbi_cookie_text.pack(fill=tk.X, pady=(0, 10))
        self.csbi_cookie_text.insert('1.0', self.exporter.user_config.get("csbi_cookie", ""))

        ttk.Label(csbi_frame,
                  text="提示：从浏览器 F12 → Network → 找到 csbi.atrust.sangfor.com 的请求 → 复制 authorization 和 Cookie\n这些通常和 icare 的不同！",
                  foreground='gray', wraplength=650).pack(pady=(5, 0))

        # ====== 第三页：查询参数 ======
        params_frame = ttk.Frame(notebook, padding="15")
        notebook.add(params_frame, text="查询参数")

        ttk.Label(params_frame, text="责任人 (personLiable):",
                  font=('Arial', 10)).pack(anchor=tk.W)
        self.person_liable_var = tk.StringVar(
            value=self.exporter.user_config.get("person_liable", "张法威12928"))
        ttk.Entry(params_frame, textvariable=self.person_liable_var, width=30).pack(anchor=tk.W, pady=(0, 10))

        ttk.Label(params_frame, text="三级部门 (personLiableDeptThird):",
                  font=('Arial', 10)).pack(anchor=tk.W)
        self.dept_third_var = tk.StringVar(
            value=self.exporter.user_config.get("person_liable_dept_third", "云计算产品服务部"))
        ttk.Entry(params_frame, textvariable=self.dept_third_var, width=30).pack(anchor=tk.W, pady=(0, 10))

        ttk.Label(params_frame, text="四级部门 (personLiableDeptFourth):",
                  font=('Arial', 10)).pack(anchor=tk.W)
        self.dept_fourth_var = tk.StringVar(
            value=self.exporter.user_config.get("person_liable_dept_fourth", "云计算服务一组"))
        ttk.Entry(params_frame, textvariable=self.dept_fourth_var, width=30).pack(anchor=tk.W, pady=(0, 10))

        ttk.Label(params_frame,
                  text="提示：换人使用时修改这三个参数即可。\n责任人格式：姓名+工号，如 张法威12928",
                  foreground='gray', wraplength=650).pack(pady=(5, 0))

        # ====== 第四页：AI 模型 ======
        ai_frame = ttk.Frame(notebook, padding="15")
        notebook.add(ai_frame, text="AI 模型")

        ttk.Label(ai_frame, text="DeepSeek API Key:",
                  font=('Arial', 10, 'bold')).pack(anchor=tk.W)
        self.deepseek_key_var = tk.StringVar(
            value=self.exporter.user_config.get("deepseek_api_key", DEFAULT_CONFIG["deepseek_api_key"]))
        ttk.Entry(ai_frame, textvariable=self.deepseek_key_var, width=50).pack(anchor=tk.W, pady=(0, 10))

        ttk.Label(ai_frame, text="DeepSeek Base URL:",
                  font=('Arial', 10, 'bold')).pack(anchor=tk.W)
        self.deepseek_url_var = tk.StringVar(
            value=self.exporter.user_config.get("deepseek_base_url", DEFAULT_CONFIG["deepseek_base_url"]))
        ttk.Entry(ai_frame, textvariable=self.deepseek_url_var, width=50).pack(anchor=tk.W, pady=(0, 10))

        ttk.Label(ai_frame,
                  text="提示：支持所有兼容 OpenAI 接口的模型。\n如换用其他模型，修改 Base URL 和 Key 即可。",
                  foreground='gray', wraplength=650).pack(pady=(5, 0))

        # ====== 底部按钮 ======
        btn_frame = ttk.Frame(self.top)
        btn_frame.pack(pady=(0, 15))

        ttk.Button(btn_frame, text="💾 保存全部配置", command=self.on_save, width=18).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(btn_frame, text="取消", command=self.on_cancel, width=12).pack(side=tk.LEFT)
        ttk.Button(btn_frame, text="🔄 恢复默认", command=self.on_reset, width=14).pack(side=tk.LEFT, padx=(20, 0))

    def on_save(self):
        config = {
            "icare_authorization": self.icare_auth_text.get('1.0', tk.END).strip(),
            "icare_cookie": self.icare_cookie_text.get('1.0', tk.END).strip(),
            "csbi_authorization": self.csbi_auth_text.get('1.0', tk.END).strip(),
            "csbi_cookie": self.csbi_cookie_text.get('1.0', tk.END).strip(),
            "user_code": self.user_code_var.get().strip(),
            "person_liable": self.person_liable_var.get().strip(),
            "person_liable_dept_third": self.dept_third_var.get().strip(),
            "person_liable_dept_fourth": self.dept_fourth_var.get().strip(),
            "deepseek_api_key": self.deepseek_key_var.get().strip(),
            "deepseek_base_url": self.deepseek_url_var.get().strip(),
        }
        self.exporter.update_user_config(config)
        self.result = True
        messagebox.showinfo("成功", "全部配置已保存！\n下次启动将自动加载。", parent=self.top)
        self.top.destroy()

    def on_cancel(self):
        self.top.destroy()

    def on_reset(self):
        if messagebox.askyesno("确认", "确定要恢复为默认配置吗？\n这将清空所有已保存的认证信息。", parent=self.top):
            self.icare_auth_text.delete('1.0', tk.END)
            self.icare_auth_text.insert('1.0', DEFAULT_CONFIG.get("icare_authorization", ""))
            self.icare_cookie_text.delete('1.0', tk.END)
            self.icare_cookie_text.insert('1.0', DEFAULT_CONFIG.get("icare_cookie", ""))
            self.csbi_auth_text.delete('1.0', tk.END)
            self.csbi_auth_text.insert('1.0', DEFAULT_CONFIG.get("csbi_authorization", ""))
            self.csbi_cookie_text.delete('1.0', tk.END)
            self.csbi_cookie_text.insert('1.0', DEFAULT_CONFIG.get("csbi_cookie", ""))
            self.user_code_var.set(DEFAULT_CONFIG.get("user_code", "12928"))
            self.person_liable_var.set(DEFAULT_CONFIG.get("person_liable", "张法威12928"))
            self.dept_third_var.set(DEFAULT_CONFIG.get("person_liable_dept_third", "云计算产品服务部"))
            self.dept_fourth_var.set(DEFAULT_CONFIG.get("person_liable_dept_fourth", "云计算服务一组"))
            self.deepseek_key_var.set(DEFAULT_CONFIG.get("deepseek_api_key", ""))
            self.deepseek_url_var.set(DEFAULT_CONFIG.get("deepseek_base_url", ""))


class Application:
    """主应用程序类"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("爽翻天录单工具")
        self.root.geometry("1000x850")
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        x = (screen_width - 1000) // 2
        y = (screen_height - 850) // 2
        self.root.geometry(f"1000x850+{x}+{y}")
        self.root.minsize(900, 700)

        self.exporter = QyWeixinChatExporter()
        self.current_question_id = None
        self.current_output_path = None
        self.current_summary = None
        self.is_manual_mode = False
        self.all_question_ids = []

        self.setup_ui()

    def _get_next_workday(self) -> str:
        """获取下一个工作日（跳过周六日）"""
        tomorrow = datetime.now() + timedelta(days=1)
        while tomorrow.weekday() >= 5:
            tomorrow += timedelta(days=1)
        return tomorrow.strftime("%Y-%m-%d")

    def get_date_options(self):
        today = datetime.now()
        options = []
        for i in range(7):
            date = today + timedelta(days=i)
            date_str = date.strftime("%Y-%m-%d")
            if i == 0:
                label = f"今天 ({date_str})"
            elif i == 1:
                label = f"明天 ({date_str})"
            elif i == 2:
                label = f"后天 ({date_str})"
            else:
                weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
                label = f"{weekdays[date.weekday()]} ({date_str})"
            options.append((label, date_str))
        return options

    def setup_ui(self):
        """设置UI界面 - 左侧侧边栏 + 右侧主区域"""
        # ========== 左侧侧边栏 ==========
        sidebar_frame = ttk.Frame(self.root, width=220)
        sidebar_frame.pack(side=tk.LEFT, fill=tk.Y, padx=(5, 0), pady=5)
        sidebar_frame.pack_propagate(False)

        sidebar_title = ttk.Label(sidebar_frame, text="Question ID 列表",
                                  font=('Arial', 12, 'bold'))
        sidebar_title.pack(pady=(10, 5))

        sidebar_btn_frame = ttk.Frame(sidebar_frame)
        sidebar_btn_frame.pack(fill=tk.X, padx=5, pady=(0, 5))

        self.refresh_btn = ttk.Button(sidebar_btn_frame, text="🔄 刷新",
                                      command=self.refresh_question_list, width=8)
        self.refresh_btn.pack(side=tk.LEFT, padx=(0, 5))

        self.settings_btn = ttk.Button(sidebar_btn_frame, text="⚙ 设置",
                                       command=self.open_settings, width=8)
        self.settings_btn.pack(side=tk.LEFT)

        ttk.Separator(sidebar_frame, orient='horizontal').pack(fill=tk.X, padx=5)

        list_container = ttk.Frame(sidebar_frame)
        list_container.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.id_tree = ttk.Treeview(list_container, show='tree', height=25)
        tree_scrollbar = ttk.Scrollbar(list_container, orient=tk.VERTICAL,
                                       command=self.id_tree.yview)
        self.id_tree.configure(yscrollcommand=tree_scrollbar.set)
        self.id_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tree_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.copy_btn = ttk.Button(sidebar_frame, text="📋 复制选中ID",
                                   command=self.copy_selected_id, state=tk.DISABLED)
        self.copy_btn.pack(pady=(5, 3))

        self.sidebar_hint = ttk.Label(sidebar_frame,
                                      text="点击选中 → 复制 → 点录单",
                                      font=('Arial', 9), foreground='gray', justify=tk.CENTER)
        self.sidebar_hint.pack(pady=(0, 10))

        self.id_tree.bind('<<TreeviewSelect>>', self.on_sidebar_select)
        self.id_tree.bind('<Double-1>', lambda e: self.copy_selected_id())

        # ========== 分隔线 ==========
        ttk.Separator(self.root, orient='vertical').pack(side=tk.LEFT, fill=tk.Y, padx=5)

        # ========== 右侧主内容区域 ==========
        main_container = ttk.Frame(self.root)
        main_container.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(5, 10), pady=5)

        title_label = ttk.Label(main_container, text="爽翻天录单工具",
                                font=('Arial', 14, 'bold'))
        title_label.pack(pady=(0, 10))

        # 信息框架
        info_frame = ttk.Frame(main_container)
        info_frame.pack(fill=tk.X, pady=(0, 10))

        ttk.Label(info_frame, text="当前Question ID:").grid(row=0, column=0, sticky=tk.W, padx=(0, 10))
        self.question_id_label = ttk.Label(info_frame, text="未选择", foreground="gray")
        self.question_id_label.grid(row=0, column=1, sticky=tk.W)

        ttk.Label(info_frame, text="录单状态:").grid(row=1, column=0, sticky=tk.W, padx=(0, 10))
        self.recording_status_label = ttk.Label(info_frame, text="未开始", foreground="gray")
        self.recording_status_label.grid(row=1, column=1, sticky=tk.W)

        ttk.Label(info_frame, text="当前模式:").grid(row=2, column=0, sticky=tk.W, padx=(0, 10))
        self.mode_label = ttk.Label(info_frame, text="自动模式", foreground="blue")
        self.mode_label.grid(row=2, column=1, sticky=tk.W)

        # 按钮框架
        button_frame = ttk.Frame(info_frame)
        button_frame.grid(row=3, column=0, columnspan=2, pady=(10, 0))

        self.record_btn = ttk.Button(button_frame, text="📝 录单（获取群聊+AI总结）",
                                     command=self.record_from_sidebar, state=tk.DISABLED)
        self.record_btn.grid(row=0, column=0, padx=(0, 10))

        self.new_task_btn = ttk.Button(button_frame, text="新建任务", command=self.new_task)
        self.new_task_btn.grid(row=0, column=1, padx=(0, 10))

        self.manual_mode_btn = ttk.Button(button_frame, text="手动录单", command=self.toggle_manual_mode)
        self.manual_mode_btn.grid(row=0, column=2, padx=(0, 10))

        self.exit_btn = ttk.Button(button_frame, text="退出程序", command=self.root.quit)
        self.exit_btn.grid(row=0, column=3)

        # 手动录单框架（默认隐藏）
        self.manual_frame = ttk.LabelFrame(main_container, text="手动录单区域", padding="10")

        ttk.Label(self.manual_frame, text="Question ID:").grid(row=0, column=0, sticky=tk.W, padx=(0, 10))
        self.manual_question_id_var = tk.StringVar()
        self.manual_question_id_entry = ttk.Entry(self.manual_frame,
                                                  textvariable=self.manual_question_id_var, width=30)
        self.manual_question_id_entry.grid(row=0, column=1, sticky=(tk.W, tk.E), pady=(0, 10))
        self.manual_question_id_var.trace('w', self.on_manual_id_changed)

        ttk.Label(self.manual_frame, text="录单内容:").grid(row=1, column=0, sticky=tk.W, padx=(0, 10))
        self.manual_text = scrolledtext.ScrolledText(self.manual_frame, wrap=tk.WORD,
                                                     height=8, state=tk.DISABLED)
        self.manual_text.grid(row=1, column=1, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 10))

        manual_date_frame = ttk.Frame(self.manual_frame)
        manual_date_frame.grid(row=2, column=1, sticky=tk.W, pady=(0, 10))
        ttk.Label(manual_date_frame, text="下一步计划时间：").grid(row=0, column=0, padx=(0, 10))
        self.manual_date_options = self.get_date_options()
        self.manual_date_var = tk.StringVar()
        self.manual_date_combo = ttk.Combobox(manual_date_frame, textvariable=self.manual_date_var,
                                              state="readonly", width=20)
        self.manual_date_combo['values'] = [o[0] for o in self.manual_date_options]
        self.manual_date_combo.current(1)
        self.manual_date_combo.grid(row=0, column=1, padx=(0, 10))

        ttk.Label(manual_date_frame, text="或自定义：").grid(row=0, column=2, padx=(10, 5))
        self.manual_custom_date_var = tk.StringVar()
        self.manual_custom_date_entry = ttk.Entry(manual_date_frame,
                                                  textvariable=self.manual_custom_date_var, width=12)
        self.manual_custom_date_entry.grid(row=0, column=3)
        self.manual_custom_date_entry.insert(0, "YYYY-MM-DD")
        self.manual_custom_date_entry.config(foreground='gray')
        self.manual_custom_date_entry.bind('<FocusIn>', self.on_manual_custom_date_focus_in)
        self.manual_custom_date_entry.bind('<FocusOut>', self.on_manual_custom_date_focus_out)

        # 手动录单三按钮
        manual_button_frame = ttk.Frame(self.manual_frame)
        manual_button_frame.grid(row=3, column=1, sticky=tk.W, pady=(0, 5))
        self.manual_root_cause_btn = ttk.Button(manual_button_frame, text="根因-环境",
                                                command=self.manual_root_cause_recording, state=tk.DISABLED)
        self.manual_root_cause_btn.grid(row=0, column=0, padx=(0, 10))
        self.manual_root_cause_internal_btn = ttk.Button(manual_button_frame, text="根因-内部",
                                                         command=self.manual_root_cause_internal_recording, state=tk.DISABLED)
        self.manual_root_cause_internal_btn.grid(row=0, column=1, padx=(0, 10))
        self.manual_solution_provided_btn = ttk.Button(manual_button_frame, text="方案-待实施",
                                                       command=self.manual_solution_provided_recording, state=tk.DISABLED)
        self.manual_solution_provided_btn.grid(row=0, column=2)
        self.manual_frame.pack_forget()

        ttk.Separator(main_container, orient='horizontal').pack(fill=tk.X, pady=10)

        # 结果区域
        result_frame = ttk.Frame(main_container)
        result_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        ttk.Label(result_frame, text="当前进展：", font=('Arial', 10, 'bold')).pack(anchor=tk.W)
        self.result_text = scrolledtext.ScrolledText(result_frame, wrap=tk.WORD, height=15)
        self.result_text.pack(fill=tk.BOTH, expand=True)

        date_frame = ttk.Frame(result_frame)
        date_frame.pack(pady=(10, 5), anchor=tk.W)
        ttk.Label(date_frame, text="下一步计划时间：", font=('Arial', 10)).grid(row=0, column=0, padx=(0, 10))
        self.date_options = self.get_date_options()
        self.date_var = tk.StringVar()
        self.date_combo = ttk.Combobox(date_frame, textvariable=self.date_var, state="readonly", width=20)
        self.date_combo['values'] = [o[0] for o in self.date_options]
        self.date_combo.current(1)
        self.date_combo.grid(row=0, column=1, padx=(0, 10))
        ttk.Label(date_frame, text="或自定义：", font=('Arial', 9)).grid(row=0, column=2, padx=(10, 5))
        self.custom_date_var = tk.StringVar()
        self.custom_date_entry = ttk.Entry(date_frame, textvariable=self.custom_date_var, width=12)
        self.custom_date_entry.grid(row=0, column=3)
        self.custom_date_entry.insert(0, "YYYY-MM-DD")
        self.custom_date_entry.config(foreground='gray')
        self.custom_date_entry.bind('<FocusIn>', self.on_custom_date_focus_in)
        self.custom_date_entry.bind('<FocusOut>', self.on_custom_date_focus_out)

        # 自动录单三按钮
        recording_frame = ttk.Frame(result_frame)
        recording_frame.pack(pady=(10, 5))
        self.root_cause_btn = ttk.Button(recording_frame, text="根因-环境",
                                         command=self.direct_root_cause_recording, state=tk.DISABLED)
        self.root_cause_btn.grid(row=0, column=0, padx=(0, 10))
        self.root_cause_internal_btn = ttk.Button(recording_frame, text="根因-内部",
                                                  command=self.direct_root_cause_internal_recording, state=tk.DISABLED)
        self.root_cause_internal_btn.grid(row=0, column=1, padx=(0, 10))
        self.solution_provided_btn = ttk.Button(recording_frame, text="方案-待实施",
                                                command=self.direct_solution_provided_recording, state=tk.DISABLED)
        self.solution_provided_btn.grid(row=0, column=2, padx=(0, 10))
        self.plan_time_label = ttk.Label(recording_frame, text="", foreground="blue")
        self.plan_time_label.grid(row=1, column=0, columnspan=3, pady=(5, 0))

        action_frame = ttk.Frame(result_frame)
        action_frame.pack(pady=(10, 0))
        self.save_btn = ttk.Button(action_frame, text="💾 保存总结", command=self.save_summary, state=tk.DISABLED)
        self.save_btn.grid(row=0, column=0, padx=(0, 10))
        self.cancel_btn = ttk.Button(action_frame, text="🔄 清空", command=self.clear_result, state=tk.DISABLED)
        self.cancel_btn.grid(row=0, column=1)

        self.status_label = ttk.Label(main_container,
                                      text="就绪 | 点击左侧ID选中 → 复制 → 点录单",
                                      relief=tk.SUNKEN, anchor=tk.W)
        self.status_label.pack(fill=tk.X)

        self.result_text.insert('1.0', "操作流程：\n1. 点击左侧[刷新]按钮加载ID列表\n2. 点击列表中的ID选中\n3. 点击[📋 复制选中ID]\n4. 点击[📝 录单]按钮获取群聊+AI总结\n5. 录单时下一步计划时间会自动从AI总结中提取")
        self.result_text.config(state=tk.DISABLED)

    # ========== 日期提取与处理 ==========

    def extract_plan_date_from_summary(self, summary_text: str) -> str:
        if not summary_text:
            return ""
        patterns = [
            r'【下一步计划时间】\s*[：:]*\s*[\(（]?\s*(\d{4}-\d{2}-\d{2})\s*[\)）]?',
            r'下一步计划时间\s*[：:]*\s*[\(（]?\s*(\d{4}-\d{2}-\d{2})\s*[\)）]?',
            r'\((\d{4}-\d{2}-\d{2})\)',
        ]
        for pattern in patterns:
            match = re.search(pattern, summary_text)
            if match:
                date_str = match.group(1)
                try:
                    datetime.strptime(date_str, "%Y-%m-%d")
                    print(f"[日期提取] 从总结中提取到计划时间: {date_str}")
                    return date_str
                except ValueError:
                    continue
        print("[日期提取] 未从总结中提取到计划时间，将使用下一个工作日")
        return ""

    def get_selected_plan_date(self):
        custom_date = self.custom_date_var.get().strip()
        if custom_date and custom_date != "YYYY-MM-DD":
            try:
                datetime.strptime(custom_date, "%Y-%m-%d")
                return custom_date
            except ValueError:
                messagebox.showwarning("警告", f"自定义日期格式错误: {custom_date}\n请使用 YYYY-MM-DD 格式")
                return None
        edited_content = self.result_text.get('1.0', tk.END).strip()
        if edited_content:
            extracted_date = self.extract_plan_date_from_summary(edited_content)
            if extracted_date:
                return extracted_date
        selected_index = self.date_combo.current()
        if selected_index >= 0 and selected_index < len(self.date_options):
            return self.date_options[selected_index][1]
        return self._get_next_workday()

    def _sync_date_combo(self, date_str: str):
        for i, (label, value) in enumerate(self.date_options):
            if value == date_str:
                self.date_combo.current(i)
                self.plan_time_label.config(text=f"📅 下一步计划时间(自动提取): {date_str}")
                return
        self.custom_date_var.set(date_str)
        self.custom_date_entry.config(foreground='black')
        self.custom_date_entry.delete(0, tk.END)
        self.custom_date_entry.insert(0, date_str)
        self.plan_time_label.config(text=f"📅 下一步计划时间(自动提取): {date_str}")

    # ========== 侧边栏方法 ==========

    def refresh_question_list(self):
        self.refresh_btn.config(state=tk.DISABLED, text="⏳ 加载中...")
        self.status_label.config(text="正在获取Question ID列表...")
        self.sidebar_hint.config(text="加载中...", foreground="orange")
        thread = threading.Thread(target=self._do_fetch_ids)
        thread.daemon = True
        thread.start()

    def _do_fetch_ids(self):
        try:
            rows = self.exporter.fetch_question_ids()
            self.root.after(0, self._on_ids_fetched, rows)
        except Exception as e:
            self.root.after(0, self._on_ids_fetch_error, str(e))

    def _on_ids_fetched(self, rows):
        for item in self.id_tree.get_children():
            self.id_tree.delete(item)
        self.all_question_ids = rows
        if not rows:
            self.id_tree.insert("", tk.END, text="暂无数据")
            self.sidebar_hint.config(text="无数据，请检查认证或点⚙设置", foreground="red")
        else:
            for row in rows:
                qid = row.get("id", "")
                self.id_tree.insert("", tk.END, text=qid)
            self.sidebar_hint.config(text=f"共 {len(rows)} 条 | 选中→复制→录单", foreground="green")
        self.refresh_btn.config(state=tk.NORMAL, text="🔄 刷新")
        self.status_label.config(text=f"就绪 | 已加载 {len(rows)} 个Question ID")

    def _on_ids_fetch_error(self, error_msg):
        self.id_tree.insert("", tk.END, text=f"错误: {error_msg[:50]}")
        self.sidebar_hint.config(text="加载失败", foreground="red")
        self.refresh_btn.config(state=tk.NORMAL, text="🔄 刷新")
        self.status_label.config(text=f"获取ID列表失败: {error_msg}")
        messagebox.showerror("错误", f"获取Question ID列表失败：\n{error_msg}")

    def on_sidebar_select(self, event):
        selection = self.id_tree.selection()
        if selection:
            self.copy_btn.config(state=tk.NORMAL)
            self.record_btn.config(state=tk.NORMAL)
            item_text = self.id_tree.item(selection[0], "text")
            if item_text and not item_text.startswith("暂无") and not item_text.startswith("错误"):
                self.current_question_id = item_text
                self.question_id_label.config(text=item_text, foreground="black")
                self.status_label.config(text=f"已选中: {item_text} | 点击[📋 复制]或[📝 录单]")

    def copy_selected_id(self):
        selection = self.id_tree.selection()
        if not selection:
            messagebox.showwarning("提示", "请先在列表中点击选中一个ID")
            return
        item_text = self.id_tree.item(selection[0], "text")
        if not item_text or item_text.startswith("暂无") or item_text.startswith("错误"):
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(item_text)
        self.root.update()
        self.sidebar_hint.config(text=f"已复制: {item_text}", foreground="blue")
        self.root.after(1500, lambda: self.sidebar_hint.config(
            text=f"共 {len(self.all_question_ids)} 条 | 选中→复制→录单", foreground="green"))

    def record_from_sidebar(self):
        if not self.current_question_id:
            messagebox.showwarning("提示", "请先在左侧列表中点击选中一个ID")
            return
        question_id = self.current_question_id
        if self.is_manual_mode:
            self.toggle_manual_mode()
        self.question_id_label.config(text=question_id, foreground="black")
        self.mode_label.config(text="自动模式", foreground="blue")
        self.reset_recording_state()
        self.result_text.config(state=tk.NORMAL)
        self.result_text.delete('1.0', tk.END)
        self.result_text.insert('1.0', f"正在处理 {question_id}，请稍候...\n")
        self.result_text.config(state=tk.DISABLED)
        self.new_task_btn.config(state=tk.DISABLED)
        self.record_btn.config(state=tk.DISABLED)
        self.save_btn.config(state=tk.DISABLED)
        self.cancel_btn.config(state=tk.DISABLED)
        self.disable_recording_buttons()
        self.status_label.config(text=f"正在处理 {question_id} - 获取群聊记录...")
        thread = threading.Thread(target=self.run_export_task, args=(question_id,))
        thread.daemon = True
        thread.start()

    def open_settings(self):
        SettingsDialog(self.root, self.exporter)

    # ========== 手动录单方法 ==========

    def toggle_manual_mode(self):
        if self.is_manual_mode:
            self.is_manual_mode = False
            self.manual_frame.pack_forget()
            self.manual_mode_btn.config(text="手动录单")
            self.mode_label.config(text="自动模式", foreground="blue")
            self.manual_question_id_var.set("")
            self.clear_manual_text()
            self.result_text.config(state=tk.NORMAL)
            self.result_text.delete('1.0', tk.END)
            self.result_text.insert('1.0', "操作流程：\n1. 点击左侧[刷新]按钮加载ID列表\n2. 点击列表中的ID选中\n3. 点击[📋 复制选中ID]\n4. 点击[📝 录单]按钮获取群聊+AI总结\n5. 录单时下一步计划时间会自动从AI总结中提取")
            self.result_text.config(state=tk.DISABLED)
            self.reset_recording_state()
            self.status_label.config(text="就绪")
        else:
            self.is_manual_mode = True
            self.manual_frame.pack(fill=tk.X, pady=(0, 10))
            self.manual_mode_btn.config(text="关闭手动录单")
            self.mode_label.config(text="手动模式", foreground="red")
            self.result_text.config(state=tk.NORMAL)
            self.result_text.delete('1.0', tk.END)
            self.result_text.insert('1.0', "手动录单模式已开启，请在上方手动录单区域输入Question ID和内容...")
            self.result_text.config(state=tk.DISABLED)
            self.disable_recording_buttons()
            self.save_btn.config(state=tk.DISABLED)
            self.cancel_btn.config(state=tk.DISABLED)
            self.status_label.config(text="手动录单模式")

    def on_manual_id_changed(self, *args):
        question_id = self.manual_question_id_var.get().strip()
        if question_id:
            self.manual_text.config(state=tk.NORMAL)
            self.manual_root_cause_btn.config(state=tk.NORMAL)
            self.manual_root_cause_internal_btn.config(state=tk.NORMAL)
            self.manual_solution_provided_btn.config(state=tk.NORMAL)
            self.question_id_label.config(text=f"手动: {question_id}", foreground="red")
            self.recording_status_label.config(text="就绪 - 手动模式", foreground="orange")
        else:
            self.manual_text.config(state=tk.DISABLED)
            self.manual_root_cause_btn.config(state=tk.DISABLED)
            self.manual_root_cause_internal_btn.config(state=tk.DISABLED)
            self.manual_solution_provided_btn.config(state=tk.DISABLED)
            if self.is_manual_mode:
                self.question_id_label.config(text="未选择", foreground="gray")
                self.recording_status_label.config(text="未开始", foreground="gray")

    def clear_manual_text(self):
        self.manual_text.config(state=tk.NORMAL)
        self.manual_text.delete('1.0', tk.END)
        self.manual_text.config(state=tk.DISABLED)

    def on_manual_custom_date_focus_in(self, event):
        if self.manual_custom_date_var.get() == "YYYY-MM-DD":
            self.manual_custom_date_entry.delete(0, tk.END)
            self.manual_custom_date_entry.config(foreground='black')

    def on_manual_custom_date_focus_out(self, event):
        if not self.manual_custom_date_var.get():
            self.manual_custom_date_entry.insert(0, "YYYY-MM-DD")
            self.manual_custom_date_entry.config(foreground='gray')

    def get_manual_selected_plan_date(self):
        custom_date = self.manual_custom_date_var.get().strip()
        if custom_date and custom_date != "YYYY-MM-DD":
            try:
                datetime.strptime(custom_date, "%Y-%m-%d")
                return custom_date
            except ValueError:
                messagebox.showwarning("警告", f"自定义日期格式错误: {custom_date}")
                return None
        selected_index = self.manual_date_combo.current()
        if selected_index >= 0 and selected_index < len(self.manual_date_options):
            return self.manual_date_options[selected_index][1]
        return self._get_next_workday()

    def manual_root_cause_recording(self):
        question_id = self.manual_question_id_var.get().strip()
        if not question_id:
            messagebox.showwarning("警告", "请先输入Question ID")
            return
        edited_content = self.manual_text.get('1.0', tk.END).strip()
        if not edited_content:
            messagebox.showwarning("警告", "录单内容为空")
            return
        next_plan_time = self.get_manual_selected_plan_date()
        if not next_plan_time:
            return
        self.recording_status_label.config(text="正在提交：根因-环境...", foreground="orange")
        self._disable_manual_buttons()
        thread = threading.Thread(target=self._do_manual_submit,
                                  args=(question_id, edited_content, next_plan_time, "root_cause"))
        thread.daemon = True
        thread.start()

    def manual_root_cause_internal_recording(self):
        question_id = self.manual_question_id_var.get().strip()
        if not question_id:
            messagebox.showwarning("警告", "请先输入Question ID")
            return
        edited_content = self.manual_text.get('1.0', tk.END).strip()
        if not edited_content:
            messagebox.showwarning("警告", "录单内容为空")
            return
        next_plan_time = self.get_manual_selected_plan_date()
        if not next_plan_time:
            return
        self.recording_status_label.config(text="正在提交：根因-内部...", foreground="orange")
        self._disable_manual_buttons()
        thread = threading.Thread(target=self._do_manual_submit,
                                  args=(question_id, edited_content, next_plan_time, "root_cause_internal"))
        thread.daemon = True
        thread.start()

    def manual_solution_provided_recording(self):
        question_id = self.manual_question_id_var.get().strip()
        if not question_id:
            messagebox.showwarning("警告", "请先输入Question ID")
            return
        edited_content = self.manual_text.get('1.0', tk.END).strip()
        if not edited_content:
            messagebox.showwarning("警告", "录单内容为空")
            return
        next_plan_time = self.get_manual_selected_plan_date()
        if not next_plan_time:
            return
        self.recording_status_label.config(text="正在提交：方案-待实施...", foreground="orange")
        self._disable_manual_buttons()
        thread = threading.Thread(target=self._do_manual_submit,
                                  args=(question_id, edited_content, next_plan_time, "solution_provided"))
        thread.daemon = True
        thread.start()

    def _disable_manual_buttons(self):
        self.manual_root_cause_btn.config(state=tk.DISABLED)
        self.manual_root_cause_internal_btn.config(state=tk.DISABLED)
        self.manual_solution_provided_btn.config(state=tk.DISABLED)

    def _enable_manual_buttons(self):
        self.manual_root_cause_btn.config(state=tk.NORMAL)
        self.manual_root_cause_internal_btn.config(state=tk.NORMAL)
        self.manual_solution_provided_btn.config(state=tk.NORMAL)

    def _do_manual_submit(self, question_id, progress_content, next_plan_time, mode):
        try:
            if mode == "root_cause":
                result = self.exporter.submit_root_cause_progress(question_id, progress_content, next_plan_time)
            elif mode == "root_cause_internal":
                result = self.exporter.submit_root_cause_internal_progress(question_id, progress_content, next_plan_time)
            elif mode == "solution_provided":
                result = self.exporter.submit_solution_provided_progress(question_id, progress_content, next_plan_time)
            else:
                result = {"success": False, "error": "未知模式"}
            self.root.after(0, self.on_manual_submit_complete, result, mode, next_plan_time)
        except Exception as e:
            self.root.after(0, self.on_manual_submit_error, str(e), mode)

    def on_manual_submit_complete(self, result, mode, next_plan_time):
        mode_names = {"root_cause": "根因-环境", "root_cause_internal": "根因-内部", "solution_provided": "方案-待实施"}
        mode_name = mode_names.get(mode, mode)
        if result.get("success"):
            self.recording_status_label.config(text=f"✅ 手动{mode_name}录单成功", foreground="green")
            messagebox.showinfo("成功", f"手动{mode_name}录单提交成功！\n\n计划时间: {next_plan_time}")
        else:
            error_msg = result.get("error", "未知错误")
            self.recording_status_label.config(text=f"❌ 手动{mode_name}录单失败: {error_msg}", foreground="red")
            messagebox.showerror("失败", f"手动{mode_name}录单提交失败！\n\n{error_msg}")
        self._enable_manual_buttons()

    def on_manual_submit_error(self, error_msg, mode):
        mode_names = {"root_cause": "根因-环境", "root_cause_internal": "根因-内部", "solution_provided": "方案-待实施"}
        mode_name = mode_names.get(mode, mode)
        self.recording_status_label.config(text=f"❌ 手动{mode_name}录单异常: {error_msg}", foreground="red")
        self._enable_manual_buttons()
        messagebox.showerror("错误", f"手动{mode_name}录单提交异常：{error_msg}")

    # ========== 自动录单方法 ==========

    def on_custom_date_focus_in(self, event):
        if self.custom_date_var.get() == "YYYY-MM-DD":
            self.custom_date_entry.delete(0, tk.END)
            self.custom_date_entry.config(foreground='black')

    def on_custom_date_focus_out(self, event):
        if not self.custom_date_var.get():
            self.custom_date_entry.insert(0, "YYYY-MM-DD")
            self.custom_date_entry.config(foreground='gray')

    def direct_root_cause_recording(self):
        if not self.current_question_id:
            messagebox.showwarning("警告", "没有可录单的问题ID")
            return
        edited_content = self.result_text.get('1.0', tk.END).strip()
        if not edited_content:
            messagebox.showwarning("警告", "总结内容为空，请先获取总结")
            return
        next_plan_time = self.get_selected_plan_date()
        if not next_plan_time:
            return
        self._sync_date_combo(next_plan_time)
        self.recording_status_label.config(text="正在提交：根因-环境...", foreground="orange")
        self.disable_recording_buttons()
        thread = threading.Thread(target=self._do_direct_submit,
                                  args=(edited_content, next_plan_time, "root_cause"))
        thread.daemon = True
        thread.start()

    def direct_root_cause_internal_recording(self):
        if not self.current_question_id:
            messagebox.showwarning("警告", "没有可录单的问题ID")
            return
        edited_content = self.result_text.get('1.0', tk.END).strip()
        if not edited_content:
            messagebox.showwarning("警告", "总结内容为空，请先获取总结")
            return
        next_plan_time = self.get_selected_plan_date()
        if not next_plan_time:
            return
        self._sync_date_combo(next_plan_time)
        self.recording_status_label.config(text="正在提交：根因-内部...", foreground="orange")
        self.disable_recording_buttons()
        thread = threading.Thread(target=self._do_direct_submit,
                                  args=(edited_content, next_plan_time, "root_cause_internal"))
        thread.daemon = True
        thread.start()

    def direct_solution_provided_recording(self):
        if not self.current_question_id:
            messagebox.showwarning("警告", "没有可录单的问题ID")
            return
        edited_content = self.result_text.get('1.0', tk.END).strip()
        if not edited_content:
            messagebox.showwarning("警告", "总结内容为空，请先获取总结")
            return
        next_plan_time = self.get_selected_plan_date()
        if not next_plan_time:
            return
        self._sync_date_combo(next_plan_time)
        self.recording_status_label.config(text="正在提交：方案-待实施...", foreground="orange")
        self.disable_recording_buttons()
        thread = threading.Thread(target=self._do_direct_submit,
                                  args=(edited_content, next_plan_time, "solution_provided"))
        thread.daemon = True
        thread.start()

    def _do_direct_submit(self, progress_content, next_plan_time, mode):
        try:
            if mode == "root_cause":
                result = self.exporter.submit_root_cause_progress(self.current_question_id, progress_content, next_plan_time)
            elif mode == "root_cause_internal":
                result = self.exporter.submit_root_cause_internal_progress(self.current_question_id, progress_content, next_plan_time)
            elif mode == "solution_provided":
                result = self.exporter.submit_solution_provided_progress(self.current_question_id, progress_content, next_plan_time)
            else:
                result = {"success": False, "error": "未知模式"}
            self.root.after(0, self.on_direct_submit_complete, result, mode, next_plan_time)
        except Exception as e:
            self.root.after(0, self.on_direct_submit_error, str(e), mode)

    def on_direct_submit_complete(self, result, mode, next_plan_time):
        mode_names = {"root_cause": "根因-环境", "root_cause_internal": "根因-内部", "solution_provided": "方案-待实施"}
        mode_name = mode_names.get(mode, mode)
        if result.get("success"):
            self.recording_status_label.config(text=f"✅ {mode_name}录单成功", foreground="green")
            self.status_label.config(text=f"{mode_name}录单提交成功！")
            messagebox.showinfo("成功", f"{mode_name}录单提交成功！\n\n计划时间: {next_plan_time}")
        else:
            error_msg = result.get("error", "未知错误")
            self.recording_status_label.config(text=f"❌ {mode_name}录单失败: {error_msg}", foreground="red")
            messagebox.showerror("失败", f"{mode_name}录单提交失败！\n\n{error_msg}")
        self.enable_recording_buttons()

    def on_direct_submit_error(self, error_msg, mode):
        mode_names = {"root_cause": "根因-环境", "root_cause_internal": "根因-内部", "solution_provided": "方案-待实施"}
        mode_name = mode_names.get(mode, mode)
        self.recording_status_label.config(text=f"❌ {mode_name}录单异常: {error_msg}", foreground="red")
        self.enable_recording_buttons()
        messagebox.showerror("错误", f"{mode_name}录单提交异常：{error_msg}")

    def new_task(self):
        dialog = QuestionIdDialog(self.root)
        self.root.wait_window(dialog.top)
        if dialog.result:
            question_id = dialog.result
            self.current_question_id = question_id
            self.question_id_label.config(text=question_id, foreground="black")
            if self.is_manual_mode:
                self.toggle_manual_mode()
            self.mode_label.config(text="自动模式", foreground="blue")
            self.reset_recording_state()
            self.result_text.config(state=tk.NORMAL)
            self.result_text.delete('1.0', tk.END)
            self.result_text.insert('1.0', f"正在处理 {question_id}，请稍候...\n")
            self.result_text.config(state=tk.DISABLED)
            self.new_task_btn.config(state=tk.DISABLED)
            self.save_btn.config(state=tk.DISABLED)
            self.cancel_btn.config(state=tk.DISABLED)
            self.disable_recording_buttons()
            self.status_label.config(text="正在获取群聊记录...")
            thread = threading.Thread(target=self.run_export_task, args=(question_id,))
            thread.daemon = True
            thread.start()

    def run_export_task(self, question_id):
        def callback(output_path, summary):
            self.root.after(0, self.on_task_complete, output_path, summary)
        try:
            self.exporter.run(question_id, callback)
        except Exception as e:
            self.root.after(0, self.on_task_error, str(e))

    def on_task_complete(self, output_path, summary):
        self.current_output_path = output_path
        self.current_summary = summary
        self.result_text.config(state=tk.NORMAL)
        self.result_text.delete('1.0', tk.END)
        if summary:
            self.result_text.insert('1.0', summary)
            self.save_btn.config(state=tk.NORMAL)
            self.cancel_btn.config(state=tk.NORMAL)
            self.enable_recording_buttons()
            extracted_date = self.extract_plan_date_from_summary(summary)
            if extracted_date:
                self._sync_date_combo(extracted_date)
        else:
            self.result_text.insert('1.0', "未获取到AI总结内容")
            self.save_btn.config(state=tk.DISABLED)
            self.cancel_btn.config(state=tk.NORMAL)
        self.result_text.config(state=tk.NORMAL)
        self.new_task_btn.config(state=tk.NORMAL)
        self.record_btn.config(state=tk.NORMAL)
        self.status_label.config(text="任务完成 - 可进行录单操作")

    def on_task_error(self, error_msg):
        self.result_text.config(state=tk.NORMAL)
        self.result_text.delete('1.0', tk.END)
        self.result_text.insert('1.0', f"任务执行失败：{error_msg}")
        self.new_task_btn.config(state=tk.NORMAL)
        self.record_btn.config(state=tk.NORMAL)
        self.status_label.config(text="任务失败")

    def enable_recording_buttons(self):
        self.root_cause_btn.config(state=tk.NORMAL)
        self.root_cause_internal_btn.config(state=tk.NORMAL)
        self.solution_provided_btn.config(state=tk.NORMAL)

    def disable_recording_buttons(self):
        self.root_cause_btn.config(state=tk.DISABLED)
        self.root_cause_internal_btn.config(state=tk.DISABLED)
        self.solution_provided_btn.config(state=tk.DISABLED)

    def reset_recording_state(self):
        self.recording_status_label.config(text="未开始", foreground="gray")
        self.plan_time_label.config(text="")
        self.date_combo.current(1)
        self.custom_date_var.set("")
        self.custom_date_entry.config(foreground='gray')
        self.custom_date_entry.delete(0, tk.END)
        self.custom_date_entry.insert(0, "YYYY-MM-DD")
        self.disable_recording_buttons()

    def save_summary(self):
        edited_content = self.result_text.get('1.0', tk.END).strip()
        if self.current_output_path:
            summary_path = self.current_output_path.replace('.txt', '_AI总结.txt')
            try:
                with open(summary_path, 'w', encoding='utf-8') as f:
                    f.write(edited_content)
                messagebox.showinfo("成功", f"总结已保存到：\n{summary_path}")
            except Exception as e:
                messagebox.showerror("错误", f"保存失败：{e}")
        else:
            messagebox.showwarning("警告", "没有可保存的文件路径")

    def clear_result(self):
        self.result_text.config(state=tk.NORMAL)
        self.result_text.delete('1.0', tk.END)
        self.result_text.insert('1.0', "操作流程：\n1. 点击左侧[刷新]按钮加载ID列表\n2. 点击列表中的ID选中\n3. 点击[📋 复制选中ID]\n4. 点击[📝 录单]按钮获取群聊+AI总结\n5. 录单时下一步计划时间会自动从AI总结中提取")
        self.result_text.config(state=tk.DISABLED)
        self.current_question_id = None
        self.current_output_path = None
        self.current_summary = None
        self.question_id_label.config(text="未选择", foreground="gray")
        self.reset_recording_state()
        self.save_btn.config(state=tk.DISABLED)
        self.cancel_btn.config(state=tk.DISABLED)
        self.status_label.config(text="就绪")

    def run(self):
        self.root.mainloop()


class QuestionIdDialog:
    """Question ID 输入对话框"""

    def __init__(self, parent):
        self.top = tk.Toplevel(parent)
        self.top.title("输入Question ID")
        self.top.geometry("400x200")
        self.top.resizable(False, False)
        self.top.transient(parent)
        self.top.grab_set()
        screen_width = self.top.winfo_screenwidth()
        screen_height = self.top.winfo_screenheight()
        x = (screen_width - 400) // 2
        y = (screen_height - 200) // 2
        self.top.geometry(f"400x200+{x}+{y}")
        self.result = None
        self.setup_ui()

    def setup_ui(self):
        main_frame = ttk.Frame(self.top, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)
        ttk.Label(main_frame, text="请输入Question ID：", font=('Arial', 12)).pack(pady=(0, 10))
        self.entry_var = tk.StringVar()
        self.entry = ttk.Entry(main_frame, textvariable=self.entry_var, font=('Arial', 12), width=30)
        self.entry.pack(pady=(0, 20))
        self.entry.focus_set()
        button_frame = ttk.Frame(main_frame)
        button_frame.pack()
        ttk.Button(button_frame, text="确定", command=self.on_ok, width=10).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(button_frame, text="取消", command=self.on_cancel, width=10).pack(side=tk.LEFT)
        self.entry.bind('<Return>', lambda e: self.on_ok())
        self.top.bind('<Escape>', lambda e: self.on_cancel())
        ttk.Label(main_frame, text="例如: Q2026042700016", foreground="gray").pack(pady=(20, 0))

    def on_ok(self):
        question_id = self.entry_var.get().strip()
        if question_id:
            self.result = question_id
            self.top.destroy()
        else:
            messagebox.showwarning("警告", "Question ID不能为空！", parent=self.top)

    def on_cancel(self):
        self.result = None
        self.top.destroy()


def main():
    app = Application()
    app.run()


if __name__ == "__main__":
    main()