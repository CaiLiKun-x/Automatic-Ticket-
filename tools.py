# -*- coding: UTF-8 -*-
"""
__Author__ = "MakiNaruto"
__Version__ = "2.1.0"
__Description__ = ""
__Created__ = 2022/5/02 14:16
"""

import re
import os
import json
import pickle
import platform
import shutil
import subprocess
import time
from urllib.parse import parse_qs, urlparse
import requests
from datetime import datetime
from bs4 import BeautifulSoup

try:
    import execjs
except ImportError:
    execjs = None

try:
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.support.wait import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.chrome.service import Service
    from selenium.common.exceptions import WebDriverException
except ImportError:
    webdriver = None
    By = None
    Keys = None
    WebDriverWait = None
    EC = None
    WebDriverException = Exception
    Service = None


REQUEST_TIMEOUT = 15

DEFAULT_HEADERS = {
    'user-agent': (
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
        'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
    ),
}

CUSTOMER_TYPE_MAP = {
    1: '身份证',
    4: '护照',
    5: '港澳居民来往内地通行证',
    6: '台湾居民来往大陆通行证',
    7: '港澳台居民居住证',
    8: '外国人永久居留身份证',
    11: '往来港澳通行证',
}


def _get_h5_token(cookies):
    token = cookies.get('_m_h5_tk') if cookies else None
    if not token:
        raise ValueError('cookies 中缺少 _m_h5_tk，当前登录态无法请求选座相关接口')
    return token.split('_')[0]


def get_chrome_version():
    """Detect installed Chrome version."""
    candidates = detect_browser_binaries()
    for browser_path in candidates:
        try:
            output = subprocess.check_output([browser_path, '--version'], stderr=subprocess.STDOUT, text=True)
            match = re.search(r'(\d+\.\d+\.\d+\.\d+)', output)
            if match:
                return match.group(1)
        except Exception:
            continue
    return None

_cached_default_driver = None
_cached_driver_checked = False

def detect_default_driver_path():
    """Detect default chromedriver path."""
    global _cached_default_driver, _cached_driver_checked
    if _cached_driver_checked:
        return _cached_default_driver
    _cached_driver_checked = True

    system_name = platform.system().lower()
    if system_name == 'linux':
        candidates = [
            os.path.join(os.getcwd(), 'chromedriver_linux'),
        ]
    elif system_name == 'windows':
        candidates = [
            os.path.join(os.getcwd(), 'chromedriver_windows'),
        ]
    else:
        candidates = [
            os.path.join(os.getcwd(), 'chromedriver_mac'),
            os.path.join(os.getcwd(), '.local-drivers', 'chromedriver-mac-x64', 'chromedriver'),
        ]
    
    for candidate in candidates:
        if os.path.exists(candidate):
            _cached_default_driver = candidate
            return candidate

    _cached_default_driver = "selenium_manager"
    return "selenium_manager"

def _resolve_chromedriver_path(driver_path=None):
    if driver_path and os.path.exists(driver_path):
        return driver_path
    
    detected = detect_default_driver_path()
    if detected and os.path.exists(detected):
        return detected
    
    return None


def detect_browser_binaries():
    candidates = []
    if platform.system().lower() == 'darwin':
        candidates.extend([
            '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
            '/Applications/Chromium.app/Contents/MacOS/Chromium',
            '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
        ])
    elif platform.system().lower() == 'windows':
        candidates.extend([
            r'C:\Program Files\Google\Chrome\Application\chrome.exe',
            r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
        ])
    else:
        candidates.extend([
            '/usr/bin/google-chrome',
            '/usr/bin/chromium',
            '/usr/bin/chromium-browser',
        ])

    found = [path for path in candidates if os.path.exists(path)]
    for binary_name in ('google-chrome', 'chromium', 'chromium-browser', 'chrome'):
        binary_path = shutil.which(binary_name)
        if binary_path and binary_path not in found:
            found.append(binary_path)
    return found


def detect_node_runtime():
    for binary_name in ('node', 'nodejs'):
        binary_path = shutil.which(binary_name)
        if binary_path:
            return binary_path
    return None


def run_doctor(config=None, driver_path=None):
    config = config or {}
    report = []

    def add_result(name, ok, detail):
        report.append({'name': name, 'ok': ok, 'detail': detail})

    add_result('python', True, platform.python_version())

    requests_installed = requests is not None
    add_result('requests', requests_installed, 'installed' if requests_installed else 'missing')
    add_result('beautifulsoup4', BeautifulSoup is not None, 'installed' if BeautifulSoup is not None else 'missing')
    add_result('selenium', webdriver is not None, 'installed' if webdriver is not None else 'missing')
    add_result('PyExecJS', execjs is not None, 'installed' if execjs is not None else 'missing')

    node_path = detect_node_runtime()
    add_result('node', bool(node_path), node_path or '未检测到 node/nodejs，PyExecJS 运行签名逻辑时会失败')

    chrome_candidates = detect_browser_binaries()
    add_result('browser', bool(chrome_candidates), chrome_candidates[0] if chrome_candidates else '未检测到 Chrome/Chromium')

    resolved_driver_path = _resolve_chromedriver_path(driver_path or config.get('driver_path'))
    if resolved_driver_path and os.path.exists(resolved_driver_path):
        add_result('chromedriver', True, resolved_driver_path)
    else:
        add_result('chromedriver', True, 'Selenium Manager 自动管理')

    config_issues = []
    if not (config.get('item_query') or config.get('item_id')):
        config_issues.append('请填写演出链接或商品 ID')

    selection_fields = [config.get('viewer'), config.get('buy_nums'), config.get('ticket_price')]
    if any(selection_fields) and not all(selection_fields):
        config_issues.append('已开始选票时，请同时具备观演人、购票数量和票价')

    if config_issues:
        add_result('config', False, '；'.join(config_issues))
    else:
        add_result('config', True, '基础配置可用')

    if config.get('buy_nums') and config.get('viewer'):
        viewer_count_ok = len(config.get('viewer', [])) == config.get('buy_nums')
        add_result(
            'viewer_count',
            viewer_count_ok,
            'viewer 数量与 buy_nums 一致' if viewer_count_ok else 'viewer 数量与 buy_nums 不一致',
        )

    try:
        response = requests.get(
            'https://g.alicdn.com/damai/??/vue-pc/0.0.70/vendor.js,vue-pc/0.0.70/perform/perform.js',
            headers=DEFAULT_HEADERS,
            timeout=REQUEST_TIMEOUT,
        )
        add_result('damai_js', response.ok, 'status_code={}'.format(response.status_code))
    except Exception as exc:
        add_result('damai_js', False, str(exc))

    try:
        commodity_param, ex_params = get_api_param()
        add_result(
            'pc_param_parse',
            True,
            'commodity keys={}, exParams keys={}'.format(len(commodity_param), len(ex_params)),
        )
    except Exception as exc:
        add_result('pc_param_parse', False, str(exc))

    return report


def print_doctor_report(report):
    print('-' * 10, '运行环境检查', '-' * 10)
    for item in report:
        status = 'OK ' if item['ok'] else 'FAIL'
        print('[{}] {:<14} {}'.format(status, item['name'], item['detail']))
    fail_count = len([item for item in report if not item['ok']])
    print('-' * 10, '检查完成', '失败 {} 项'.format(fail_count), '-' * 10)


def _create_chrome_driver(option, driver_path=None):
    if webdriver is None:
        raise RuntimeError('未安装 selenium，请先执行 pip install -r requirements.txt')

    resolved_path = _resolve_chromedriver_path(driver_path)

    if resolved_path and os.path.exists(resolved_path):
        if Service is not None:
            return webdriver.Chrome(service=Service(resolved_path), options=option)
        return webdriver.Chrome(resolved_path, options=option)
    
    if Service is not None:
        return webdriver.Chrome(service=Service(), options=option)
    return webdriver.Chrome(options=option)


def extract_cookies(driver):
    login_cookies = {}
    for cookie in driver.get_cookies():
        login_cookies[cookie['name']] = cookie['value']
    return login_cookies


def parse_item_id(item_value):
    if item_value is None:
        raise ValueError('请先输入大麦演出链接或商品 ID')

    value = str(item_value).strip()
    if not value:
        raise ValueError('请先输入大麦演出链接或商品 ID')
    if value.isdigit():
        return int(value)

    parsed = urlparse(value)
    query = parse_qs(parsed.query)
    if query.get('id') and query['id'][0].isdigit():
        return int(query['id'][0])

    match = re.search(r'item(?:Id)?[=/](\d{6,})', value)
    if match:
        return int(match.group(1))

    raise ValueError('无法从输入内容中解析商品 ID，请粘贴完整的大麦演出链接或商品 ID')


def fetch_item_page_snapshot(item_value):
    item_id = parse_item_id(item_value)
    item_url = f'https://detail.damai.cn/item.htm?id={item_id}'
    response = requests.get(item_url, headers=DEFAULT_HEADERS, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, 'html.parser')

    def load_json_node(node_id):
        node = soup.find(id=node_id)
        if not node:
            return {}
        try:
            return json.loads(node.get_text())
        except Exception:
            return {}

    vm_data = load_json_node('dataDefault')
    static_data = load_json_node('staticDataDefault')
    title = soup.title.text.strip() if soup.title else ''
    return {
        'item_id': item_id,
        'item_url': item_url,
        'title': title,
        'vm_data': vm_data,
        'static_data': static_data,
    }


def fetch_ticket_options(item_value):
    item_id = parse_item_id(item_value)
    cookies = load_cookies() or {}
    if not cookies or not check_login_status(cookies):
        raise RuntimeError('当前没有有效登录态，请先完成扫码登录')
        
    session = requests.Session()
    session.cookies.update(cookies)
    
    headers = dict(DEFAULT_HEADERS)
    headers.update({
        'referer': f'https://detail.damai.cn/item.htm?id={item_id}',
        'accept': 'application/json, text/plain, */*',
    })

    params = {
        'itemId': item_id,
        'apiVersion': '2.0',
        'dmChannel': 'pc@damai_pc',
        'bizCode': 'ali.china.damai',
        'scenario': 'itemsku',
        'dataType': '',
        'dataId': '',
        'privilegeActId': '',
    }
    
    response = session.get('https://detail.damai.cn/subpage', headers=headers, params=params, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    text = response.text
    
    if text.startswith('null(') or text.startswith('__jp0('):
        payload = json.loads(text[text.find('(') + 1:-1])
    elif '<html' in text.lower() or 'punish' in text:
         raise RuntimeError('被大麦风控拦截，请先在浏览器中登录大麦并手动访问一次演出详情页')
    else:
        payload = json.loads(text)

    sku_list = payload.get('perform', {}).get('skuList', [])
    sku_btn_list = payload.get('skuPagePcBuyBtn', {}).get('skuBtnList', [])
    price_options = []
    for index, sku in enumerate(sku_list):
        btn_info = sku_btn_list[index] if index < len(sku_btn_list) else {}
        price_options.append(
            {
                'sku_id': sku.get('skuId'),
                'price': sku.get('price'),
                'price_name': sku.get('priceName') or sku.get('skuName') or '',
                'btn_text': btn_info.get('btnText', ''),
                'index': index,
            }
        )

    item_base = {}
    venue = {}
    try:
        item_url = f'https://detail.damai.cn/item.htm?id={item_id}'
        item_resp = session.get(item_url, headers=headers, timeout=REQUEST_TIMEOUT)
        soup = BeautifulSoup(item_resp.text, 'html.parser')
        vm_data_node = soup.find(id='dataDefault')
        static_data_node = soup.find(id='staticDataDefault')
        vm_data = json.loads(vm_data_node.get_text()) if vm_data_node else {}
        static_data = json.loads(static_data_node.get_text()) if static_data_node else {}
        item_base = static_data.get('itemBase') or {}
        venue = static_data.get('venue') or {}
        title = item_base.get('itemName') or (soup.title.text.strip() if soup.title else '')
    except Exception:
        title = ''
        vm_data = {}

    return {
        'item_id': item_id,
        'item_url': f'https://detail.damai.cn/item.htm?id={item_id}',
        'title': title,
        'price_range': vm_data.get('priceRange') or '',
        'sell_start_time': vm_data.get('sellStartTimeStr') or '',
        'city_name': item_base.get('cityName') or venue.get('venueCityName') or '',
        'venue_name': venue.get('venueName') or '',
        'tour_projects': [],
        'ticket_options': price_options,
        'raw_payload': payload,
    }


def save_cookies(login_cookies):
    """ 保存cookies """
    with open('cookies.pkl', 'wb') as fw:
        pickle.dump(login_cookies, fw)


def load_cookies():
    """ 读取保存的cookies """
    try:
        with open('cookies.pkl', 'rb') as fr:
            cookies = pickle.load(fr)
        return cookies
    except Exception as e:
        print('-' * 10, '加载cookies失败', '-' * 10)
        print(e)


def check_login_status(login_cookies):
    """ 检测是否登录成功 """
    headers = dict(DEFAULT_HEADERS)
    targets = [
        ('https://passport.damai.cn/accountinfo/accountsetting', '我的大麦-账号设置'),
    ]
    for url, expected_title in targets:
        try:
            response = requests.get(url, headers=headers, cookies=login_cookies, timeout=5)
            personal_info = BeautifulSoup(response.text, 'html.parser')
            title = personal_info.title.text.strip() if personal_info.title else ''
            if title == expected_title:
                return True
        except Exception:
            continue
    return False


def account_login(login_type: str, login_id=None, login_password=None, driver_path=None):
    """
    登录大麦网

    :param login_id:
    :param login_password:
    :param login_type:  选择哪种方式进行登录
    :return:
    """
    damai_title = '大麦网-全球演出赛事官方购票平台-100%正品、先付先抢、在线选座！'

    login_url = 'https://passport.damai.cn/login'
    option = webdriver.ChromeOptions()  # 默认Chrome浏览器
    # 关闭开发者模式, window.navigator.webdriver 控件检测到你是selenium进入，若关闭会导致出现滑块并无法进入。
    option.add_experimental_option('excludeSwitches', ['enable-automation'])
    option.add_argument('--disable-blink-features=AutomationControlled')
    # option.add_argument('headless')               # Chrome以后台模式进行，注释以进行调试
    # option.add_argument('window-size=1920x1080')  # 指定分辨率
    # option.add_argument('no-sandbox')             # 取消沙盒模式
    # option.add_argument('--disable-gpu')          # 禁用GPU加速
    # option.add_argument('disable-dev-shm-usage')  # 大量渲染时候写入/tmp而非/dev/shm
    driver = _create_chrome_driver(option, driver_path=driver_path)
    driver.set_page_load_timeout(60)

    try:
        driver.get(login_url)
        if login_type == 'account':
            print('正在打开账号登录页面...')
            driver.switch_to.frame('alibaba-login-box')
            driver.find_element(By.NAME, 'fm-login-id').send_keys(login_id)
            driver.find_element(By.NAME, 'fm-login-password').send_keys(login_password)
            driver.find_element(By.CLASS_NAME, 'password-login').send_keys(Keys.ENTER)
            print('已提交账号密码，等待登录完成...')
            WebDriverWait(driver, 180, 0.5).until(EC.title_contains(damai_title))
            login_cookies = extract_cookies(driver)
            return login_cookies if check_login_status(login_cookies) else {}

        print('请在弹出的 Chrome 窗口中完成大麦扫码登录...')
        end_time = time.time() + 180
        while time.time() < end_time:
            try:
                login_cookies = extract_cookies(driver)
                if login_cookies and check_login_status(login_cookies):
                    print('扫码登录成功，正在保存登录态...')
                    return login_cookies
            except WebDriverException:
                print('Chrome 窗口已关闭，扫码登录中断。')
                return {}
            time.sleep(2)

        print('扫码登录超时，请重试。')
        return {}
    finally:
        driver.quit()


_cookies_valid_cache = None
_cookies_valid_cache_time = 0

def has_valid_cookies(cookie_path='cookies.pkl'):
    global _cookies_valid_cache, _cookies_valid_cache_time
    if not os.path.exists(cookie_path):
        _cookies_valid_cache = False
        _cookies_valid_cache_time = 0
        return False
    now = time.time()
    if _cookies_valid_cache is not None and now - _cookies_valid_cache_time < 60:
        return _cookies_valid_cache
    cookies = load_cookies()
    result = bool(cookies) and check_login_status(cookies)
    _cookies_valid_cache = result
    _cookies_valid_cache_time = now
    return result


def fetch_customer_list(cookies):
    if not cookies or not check_login_status(cookies):
        raise ValueError('当前没有有效登录态，请先完成扫码登录')

    headers = dict(DEFAULT_HEADERS)
    headers.update({
        'referer': 'https://passport.damai.cn/customerManage/customerManageIndex',
        'origin': 'https://passport.damai.cn',
        'x-requested-with': 'XMLHttpRequest',
        'accept': 'application/json, text/javascript, */*; q=0.01',
    })
    response = requests.post(
        'https://passport.damai.cn/customerManage/getCustomerList',
        data={'token': int(time.time() * 1000)},
        cookies=cookies,
        headers=headers,
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get('errorCode') != '0000':
        raise RuntimeError(payload.get('info') or '获取常用购票人失败')

    body = payload.get('body') or []
    customers = json.loads(body) if isinstance(body, str) else body
    return [
        {
            'name': item.get('maskedIdentityName') or '',
            'identity_type': item.get('identityType'),
            'identity_type_name': CUSTOMER_TYPE_MAP.get(item.get('identityType'), '其他证件'),
            'identity_no': item.get('maskedIdentityNo') or '',
            'identity_hash': item.get('identityHash') or '',
        }
        for item in customers
    ]


def get_api_param():
    """ 获取请求大麦API所必须的一些参数, 可能大麦网js代码更新后需要修改此函数内的代码以重新获得参数信息 """

    def format_param(context):
        param = []
        for line in context.split(','):
            k, v = line.split(':')
            param.append('"{}":{}'.format(k, v))
        param = json.loads('{' + ','.join(param) + '}')
        return param

    js_code_define = requests.get(
        "https://g.alicdn.com/damai/??/vue-pc/0.0.70/vendor.js,vue-pc/0.0.70/perform/perform.js",
        headers=DEFAULT_HEADERS,
        timeout=REQUEST_TIMEOUT,
    ).text
    # 获取商品SKU的API参数
    commodity_match = re.search(r'getSkuData:function.*?\|\|""}}', js_code_define)
    if commodity_match is None:
        raise RuntimeError('未能从大麦前端脚本中解析商品参数，当前 PC 端页面结构可能已变更')
    commodity_param = commodity_match.group()
    commodity_data_match = re.search(r'data:{.*?\|\|""}}', commodity_param)
    if commodity_data_match is None:
        raise RuntimeError('未能从大麦前端脚本中解析 SKU 参数，当前 PC 端接口可能已变更')
    commodity_param = commodity_data_match.group()
    commodity_param = commodity_param.replace('data:{', ''). \
        replace('this.vmSkuData.privilegeId||""}}', '""'). \
        replace('itemId:e', 'itemId:""')
    commodity_param = format_param(commodity_param)
    # 获取订单购买用户的API参数
    ex_params_match = re.search(r',i=Z}else{.*?;e&&', js_code_define)
    if ex_params_match is None:
        raise RuntimeError('未能从大麦前端脚本中解析 exParams，当前 PC 端接口可能已变更')
    ex_params = ex_params_match.group()
    ex_param_data_match = re.search(r'{.*}', ex_params)
    if ex_param_data_match is None:
        raise RuntimeError('未能解析 exParams 内容，当前 PC 端接口可能已变更')
    ex_params = ex_param_data_match.group()
    ex_params = ex_params.replace('{var u=', '')[1:-1]
    ex_params = format_param(ex_params)
    return commodity_param, ex_params


def get_sign_code(h5_token: str, time_stamp, api_param) -> str:
    """
    返回请求选座信息接口必备的sign信息

    :return:
    """
    if execjs is None:
        raise RuntimeError('未安装 PyExecJS，请先执行 pip install -r requirements.txt')
    if not detect_node_runtime():
        raise RuntimeError('未检测到 node/nodejs，PyExecJS 无法执行签名脚本')
    node = execjs.get()
    with open('signcode.js', 'r', encoding='utf-8') as f:
        js_file = f.read()
    js_exec = node.compile(js_file)
    param1 = '{}&{}&12574478&'.format(h5_token, time_stamp)

    context = param1 + api_param
    sign_code = js_exec.call('calcaulate', context)
    return sign_code


def get_select_seat_params(item_id, data_id=None):
    """ 获取座位信息的必备参数 """
    headers = {
        'authority': 'detail.damai.cn',
        'accept': '*/*',
        'accept-language': 'zh,en;q=0.9,en-US;q=0.8,zh-CN;q=0.7',
        'referer': 'https://detail.damai.cn/item.htm?spm=a2oeg.home.card_1.ditem_1.591b23e1qozgyw&id=671100996170',
        'sec-ch-ua': '" Not A;Brand";v="99", "Chromium";v="100", "Google Chrome";v="100"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"macOS"',
        'sec-fetch-dest': 'script',
        'sec-fetch-mode': 'no-cors',
        'sec-fetch-site': 'same-origin',
        'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/100.0.4896.127 Safari/537.36',
    }

    params = {"itemId": item_id,
              "dataId": data_id,
              "dataType": 4,
              "apiVersion": 2.0,
              "dmChannel": "damai_pc",
              "bizCode": "ali.china.damai",
              "scenario": "itemsku"
              }

    response = requests.get('https://detail.damai.cn/subpage', headers=headers, params=params, timeout=REQUEST_TIMEOUT)
    if response.status_code == 200:
        result = json.loads(response.text[5:-1])
        item_basic_info = result.get('itemBasicInfo')
        city_id = item_basic_info.get('nationalStandardCityId')
        project_id = item_basic_info.get('projectId')
        item_id = item_basic_info.get('itemId')
        perform_id = result.get('perform').get('performId')
        return city_id, project_id, item_id, perform_id


def get_seat_dynamic_info(cookies, project_id, item_id, perform_id):
    """ 获取 standId, 用于获取所有座位信息 """
    headers = {
        'authority': 'mtop.damai.cn',
        'accept': 'application/json',
        'accept-language': 'zh,en;q=0.9,en-US;q=0.8,zh-CN;q=0.7',
        'content-type': 'application/x-www-form-urlencoded',
        # Requests sorts cookies= alphabetically
        # 'cookie': 'cna=QAvhGhruGS4CAXx+ibfGKnY/; t=1ff77fc3f03114d784e6055f2e58128e; damai.cn_email=23964951@qq.com; damai.cn_nickName=MakiNaruto; munb=4031179480; xlly_s=1; cookie2=109b25aa6388dfbc71b8d6cb05dbb154; _tb_token_=3e87e37a17bde; _samesite_flag_=true; _hvn_login=18; csg=21db6663; damai.cn_user=SHm/AXRMF7mxpN8uip9sNS+4EH/qiS5ef3Q/K/+slykinDgISXh0XsCSZVMGSCKgGxb2+Rjuqig=; damai.cn_user_new=SHm%2FAXRMF7mxpN8uip9sNS%2B4EH%2FqiS5ef3Q%2FK%2F%2BslykinDgISXh0XsCSZVMGSCKgGxb2%2BRjuqig%3D; h5token=3936e2bf88964af2a37c20b092c61c75_1_1; damai_cn_user=SHm%2FAXRMF7mxpN8uip9sNS%2B4EH%2FqiS5ef3Q%2FK%2F%2BslykinDgISXh0XsCSZVMGSCKgGxb2%2BRjuqig%3D; loginkey=3936e2bf88964af2a37c20b092c61c75_1_1; user_id=108050604; _m_h5_tk=2ef39e419fe42af48f9fb3adc7e043df_1651324694423; _m_h5_tk_enc=a442fe5379084c1830b4418f456f7fb3; tfstk=c4McBWjbVz_B4DFoOKwXCmEadKORZ9Wa-AkSUn0_9Hotq0MPi_CPTJd2qrYBu11..; l=eBgKXWFnLg3Eg5F3BOfwourza77OSIRAguPzaNbMiOCPOTfp5_f1W6qQzd89C3GNh6zeR3J8Iu2zBeYBcSvEdvNX0cWf96Hmn; isg=BEhIJmYUvgYlEtLl2khALh8EGbBa8az7J9rUOgL5lEO23ehHqgF8i95bVb2tbWTT',
        'origin': 'https://seatsvc.damai.cn',
        'referer': 'https://seatsvc.damai.cn/',
        'sec-ch-ua': '" Not A;Brand";v="99", "Chromium";v="100", "Google Chrome";v="100"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"macOS"',
        'sec-fetch-dest': 'empty',
        'sec-fetch-mode': 'cors',
        'sec-fetch-site': 'same-site',
        'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/100.0.4896.127 Safari/537.36',
    }
    h5_token = _get_h5_token(cookies)
    time_stamp = int(datetime.now().timestamp() * 1000)
    api_param = json.dumps({'projectId': project_id,
                            'performanceId': perform_id,
                            'itemId': item_id,
                            'hasPromotion': 'true',
                            'dmChannel': 'pc@damai_pc'}).replace(' ', '')
    sign_code = get_sign_code(h5_token, time_stamp, api_param)

    params = {
        'jsv': '2.6.0',
        'appKey': '12574478',
        't': time_stamp,
        'sign': sign_code,
        'type': 'originaljson',
        'dataType': 'json',
        'v': '1.0',
        'H5Request': 'true',
        'AntiCreep': 'true',
        'AntiFlood': 'true',
        'api': 'mtop.damai.wireless.seat.dynamicinfo',
        'data': api_param,
    }

    response = requests.get('https://mtop.damai.cn/h5/mtop.damai.wireless.seat.dynamicinfo/1.0/', params=params,
                            cookies=cookies, headers=headers, timeout=REQUEST_TIMEOUT)
    if response.status_code == 200:
        result = json.loads(response.text).get('data')
        if not result:
            raise RuntimeError('获取座位动态信息失败，返回数据为空')
        stand_id = result.get('standColorList')[0].get('standId')
        seat_price_list = result.get('priceList')
        return stand_id, seat_price_list


def get_select_seat_api(cookies, perform_id, city_id):
    """ 得到请求所有座位信息的api地址 """
    h5_token = _get_h5_token(cookies)
    time_stamp = int(datetime.now().timestamp() * 1000)
    api_param = json.dumps({"cityId": city_id,
                            "pfId": 2147483647 ^ int(perform_id),
                            "excludestatus": True,
                            "svgEncVer": "1.0",
                            "dmChannel": "pc@damai_pc"}).replace(' ', '')
    sign_code = get_sign_code(h5_token, time_stamp, api_param)
    headers = {
        'authority': 'mtop.damai.cn',
        'accept': 'application/json',
        'accept-language': 'zh,en;q=0.9,en-US;q=0.8,zh-CN;q=0.7',
        'content-type': 'application/x-www-form-urlencoded',
        'origin': 'https://seatsvc.damai.cn',
        'referer': 'https://seatsvc.damai.cn/',
        'sec-ch-ua': '" Not A;Brand";v="99", "Chromium";v="100", "Google Chrome";v="100"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"macOS"',
        'sec-fetch-dest': 'empty',
        'sec-fetch-mode': 'cors',
        'sec-fetch-site': 'same-site',
        'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/100.0.4896.127 Safari/537.36',
    }

    params = {
        'jsv': '2.6.0',
        'appKey': '12574478',
        't': time_stamp,
        'sign': sign_code,
        'type': 'originaljson',
        'dataType': 'json',
        'v': '1.3',
        'H5Request': 'true',
        'AntiCreep': 'true',
        'AntiFlood': 'true',
        'api': 'mtop.damai.wireless.project.getB2B2CAreaInfo',
        'data': api_param,
    }
    response = requests.get('https://mtop.damai.cn/h5/mtop.damai.wireless.project.getb2b2careainfo/1.3/',
                            headers=headers, params=params, cookies=cookies, timeout=REQUEST_TIMEOUT)
    if response.status_code == 200:
        api_text = json.loads(response.text).get('data', {}).get('result')
        api_info = json.loads(api_text).get('seatQuYu') if api_text else None
        if not api_info:
            raise RuntimeError('获取座位资源地址失败，返回数据为空')
        api_address = api_info.get('resourcesPath')
        return api_address


def get_valuable_seat_id(cookies, project_id, perform_id, city_id, stand_id):
    """ 获取可用的座位信息 """
    h5_token = _get_h5_token(cookies)
    time_stamp = int(datetime.now().timestamp() * 1000)
    api_param = json.dumps({"cityId": city_id,
                            "pfId": 2147483647 ^ int(perform_id),
                            "standIds": stand_id,
                            "channel": 100100010001,
                            "projectId": project_id,
                            "lessFirst": True,
                            "dmChannel": "pc@damai_pc"}).replace(' ', '')
    sign_code = get_sign_code(h5_token, time_stamp, api_param)

    headers = {
        'authority': 'mtop.damai.cn',
        'accept': 'application/json',
        'accept-language': 'zh,en;q=0.9,en-US;q=0.8,zh-CN;q=0.7',
        'content-type': 'application/x-www-form-urlencoded',
        'origin': 'https://seatsvc.damai.cn',
        'referer': 'https://seatsvc.damai.cn/',
        'sec-ch-ua': '" Not A;Brand";v="99", "Chromium";v="100", "Google Chrome";v="100"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"macOS"',
        'sec-fetch-dest': 'empty',
        'sec-fetch-mode': 'cors',
        'sec-fetch-site': 'same-site',
        'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/100.0.4896.127 Safari/537.36',
    }

    params = {
        'jsv': '2.6.0',
        'appKey': '12574478',
        't': time_stamp,
        'sign': sign_code,
        'type': 'originaljson',
        'dataType': 'json',
        'v': '1.0',
        'H5Request': 'true',
        'AntiCreep': 'true',
        'AntiFlood': 'true',
        'api': 'mtop.damai.wireless.seat.queryseatstatus',
        'data': api_param
    }

    response = requests.get('https://mtop.damai.cn/h5/mtop.damai.wireless.seat.queryseatstatus/1.0/', params=params,
                            cookies=cookies, headers=headers, timeout=REQUEST_TIMEOUT)
    if response.status_code == 200:
        seat_data = json.loads(response.text)
        seat_data = seat_data.get('data')
        return seat_data


def create_seat_dict(detail, save_dict):
    """ 构建座位层级信息 """
    floor = detail.get('fn')
    row = detail.get('x')
    col = detail.get('y')
    sid = detail.get('sid')
    if floor not in save_dict:
        save_dict.update({floor: {}})
    if row not in save_dict.get(floor):
        save_dict[floor].update({row: {}})
    if col not in save_dict.get(floor).get(row):
        save_dict[floor][row].update({col: sid})


def format_valuable_seatid(all_seats_info, valuable_seats_info, price_id):
    """ 格式化 seatid 相关信息 """
    sid2coordinate = {}
    coordinate2sid = {}

    for detail in all_seats_info.get('seats', []):
        create_seat_dict(detail, coordinate2sid)
        sid2coordinate.update({
            detail.get('sid'): {
                'sid': detail.get('sid'),
                'plid': detail.get('plid'),
                'fn': detail.get('fn'),
                'x': detail.get('x'),
                'y': detail.get('y')
            }})

    if 'noseat' in valuable_seats_info:
        # 去除不可用的座位信息
        noseat_data = valuable_seats_info.get('noseat')
        for line in noseat_data:
            sid = line.get('sid')
            detail = sid2coordinate.get(sid)
            if not detail:
                continue
            floor = detail.get('fn')
            row = detail.get('x')
            col = detail.get('y')
            if floor in coordinate2sid and row in coordinate2sid[floor]:
                coordinate2sid[floor][row].pop(col, None)
        for sid, detail in sid2coordinate.items():
            if detail.get('plid') != price_id:
                floor = detail.get('fn')
                row = detail.get('x')
                col = detail.get('y')
                if floor in coordinate2sid and row in coordinate2sid[floor]:
                    coordinate2sid[floor][row].pop(col, None)
        return coordinate2sid
    else:
        valuable_sid = {}
        seat_data = valuable_seats_info.get('seat', [])
        for line in seat_data:
            sid = line.get('sid')
            detail = sid2coordinate.get(sid)
            if detail and detail.get('plid') == price_id:
                create_seat_dict(detail, valuable_sid)
        return valuable_sid


def pick_seat(valuable_seat, stand_id, buy_nums):
    """ 简单实现选取座位信息 """
    selected_seats = []
    for floor, floor_info in valuable_seat.items():
        for row, row_info in floor_info.items():
            for col, sid in row_info.items():
                selected_seats.append({'seatId': sid, 'standId': stand_id})
                if len(selected_seats) == buy_nums:
                    return selected_seats
    return selected_seats
