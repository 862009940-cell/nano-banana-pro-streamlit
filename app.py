import os
import time
import requests
import streamlit as st
from datetime import datetime

# ================= 配置区 =================
RUNNINGHUB_API_KEY = "8ea8beaa687b411e98ddd40a84d2d587"
UGUU_UPLOAD_URL = "https://uguu.se/upload.php"
SUBMIT_URL = "https://www.runninghub.ai/openapi/v2/rhart-image-n-pro/edit"
QUERY_URL = "https://www.runninghub.ai/openapi/v2/query"
# ==========================================

# 设置页面基本配置
st.set_page_config(
    page_title="AI 图像生成工作台",
    page_icon="✨",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 初始化 Session State (用于替代原来的全局历史记录内存)
if "history" not in st.session_state:
    st.session_state.history = []
if "current_image" not in st.session_state:
    st.session_state.current_image = None


def upload_to_uguu(uploaded_file):
    """将 Streamlit 的上传文件上传到 uguu.se 临时图床，返回公网 URL"""
    try:
        # 准备文件数据
        files = {
            'files[]': (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)
        }
        response = requests.post(UGUU_UPLOAD_URL, files=files)
        if response.status_code == 200:
            data = response.json()
            if data.get('success'):
                return data['files'][0]['url']
            else:
                st.error(f"图床返回错误: {data}")
        else:
            st.error(f"图床响应异常: {response.status_code}")
    except Exception as e:
        st.error(f"上传失败详情: {str(e)}")
    return None


def submit_task(image_urls, prompt, aspect_ratio, resolution):
    """向 RunningHub 提交生成任务"""
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {RUNNINGHUB_API_KEY}",
    }
    payload = {
        "imageUrls": image_urls,
        "prompt": prompt,
        "aspectRatio": aspect_ratio,
        "resolution": resolution,
    }
    response = requests.post(SUBMIT_URL, headers=headers, json=payload)
    if response.status_code == 200:
        return response.json()
    else:
        st.error(f"RunningHub API Error: {response.text}")
        return None


def check_status(task_id):
    """查询任务状态"""
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {RUNNINGHUB_API_KEY}",
    }
    response = requests.post(QUERY_URL, headers=headers, json={"taskId": task_id})
    return response.json() if response.status_code == 200 else None


# ================= 侧边栏：控制面板 =================
with st.sidebar:
    st.title("✨ AI 图像生成")
    st.caption("Powered by RunningHub")
    st.divider()

    uploaded_files = st.file_uploader(
        "📷 参考图片 (可选，最多10张)",
        accept_multiple_files=True,
        type=['png', 'jpg', 'jpeg', 'webp']
    )

    prompt = st.text_area(
        "✏️ 提示词",
        placeholder="描述你想要生成的图像...例如：一只穿着宇航服的猫咪在月球表面漫步...",
        height=150
    )

    st.markdown("**⚙️ 生成参数**")
    col1, col2 = st.columns(2)
    with col1:
        aspect_ratio = st.selectbox(
            "比例",
            ["1:1", "16:9", "9:16", "4:3", "3:4", "2:3"],
            index=5
        )
    with col2:
        resolution = st.selectbox(
            "分辨率",
            ["1k", "2k", "4k"],
            index=1
        )

    generate_btn = st.button("🎨 开始生成", use_container_width=True, type="primary")

# ================= 主区域：结果与逻辑 =================
main_col1, main_col2 = st.columns([2, 1])  # 左侧显示大图，右侧留白或用于其他

# --- 核心生成逻辑 ---
if generate_btn:
    if not prompt.strip():
        st.sidebar.error("请输入提示词！")
    elif len(uploaded_files) > 10:
        st.sidebar.error("最多只能上传10张参考图片！")
    else:
        with st.status("🚀 准备生成...", expanded=True) as status:
            # 1. 上传图片
            public_image_urls = []
            if uploaded_files:
                status.update(label="正在上传参考图片到云端...", state="running")
                for f in uploaded_files:
                    url = upload_to_uguu(f)
                    if url:
                        public_image_urls.append(url)

            # 2. 提交任务
            status.update(label="正在向 RunningHub 提交任务...", state="running")
            submit_res = submit_task(public_image_urls, prompt, aspect_ratio, resolution)

            if submit_res and "taskId" in submit_res:
                task_id = submit_res["taskId"]
                status.update(label="AI 正在创作，请稍候...", state="running")

                # 3. 轮询状态
                while True:
                    status_data = check_status(task_id)
                    if status_data:
                        task_status = status_data.get('status')
                        if task_status == 'SUCCESS' and status_data.get('results'):
                            final_url = status_data['results'][0]['url']
                            st.session_state.current_image = final_url

                            # 保存到历史记录
                            st.session_state.history.insert(0, {
                                'url': final_url,
                                'prompt': prompt,
                                'time': datetime.now().strftime('%H:%M:%S'),
                                'taskId': task_id
                            })
                            # 限制历史记录数量
                            if len(st.session_state.history) > 50:
                                st.session_state.history.pop()

                            status.update(label="✨ 生成完成！", state="complete")
                            break
                        elif task_status == 'FAILED':
                            error_msg = status_data.get('errorMessage', '未知错误')
                            status.update(label=f"❌ 生成失败: {error_msg}", state="error")
                            break
                    time.sleep(2)  # 每 2 秒查询一次
            else:
                status.update(label="❌ 任务提交失败", state="error")

# --- UI 展示：当前生成 ---
st.subheader("🖼️ 当前生成")
if st.session_state.current_image:
    st.image(st.session_state.current_image, use_container_width=True)
else:
    st.info("👈 在左侧输入提示词，点击生成按钮开始创作")

st.divider()

# --- UI 展示：历史记录 ---
col_hist1, col_hist2 = st.columns([10, 1])
with col_hist1:
    st.subheader(f"📜 历史记录 ({len(st.session_state.history)})")
with col_hist2:
    if st.button("🗑️ 清空", help="清空所有历史记录"):
        st.session_state.history = []
        st.rerun()

if not st.session_state.history:
    st.caption("暂无历史记录")
else:
    # 瀑布流网格展示历史记录，每行 4 张图
    cols = st.columns(4)
    for i, item in enumerate(st.session_state.history):
        with cols[i % 4]:
            st.image(item["url"], use_container_width=True)
            # 点击历史图片可以放大或重新设为当前图片 (Streamlit 原生支持点击图片放大)
            st.caption(f"🕒 {item['time']} | {item['prompt'][:15]}...")