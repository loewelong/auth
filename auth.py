# -*- coding: utf-8 -*-
import re
import os
import sys
import json
import time
import logging

if sys.version_info < (3, 0):
	print("please use python3")
	exit(127)

DIR = os.path.dirname(os.path.abspath(__file__))
import requests
from bs4 import BeautifulSoup

PORTAL_URL = 'http://captive.v2ex.co/generate_204'
CONFIG_FILE = os.path.join(DIR, 'config.json')
LOG_FILE = os.path.join(DIR, 'auth.log')

DEFAULT_TIMEOUT = 10
MAX_BACKOFF = 300  # 最大退避间隔 5 分钟

requests.adapters.DEFAULT_RETRIES = 2

logging.basicConfig(
	level=logging.INFO,
	format='%(asctime)s - %(levelname)s - %(message)s',
	handlers=[
		logging.FileHandler(LOG_FILE, encoding='utf-8'),
		logging.StreamHandler()
	]
)

for _name in ('urllib3', 'requests', 'requests.packages.urllib3'):
	_logger = logging.getLogger(_name)
	_logger.setLevel(logging.WARNING)
	_logger.propagate = False

def load_config():
	with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
		return json.load(f)

# 返回三态: 'connected' / 'needs_auth' / 'unreachable'
def check_connection(timeout=DEFAULT_TIMEOUT):
	try:
		s = requests.session()
		s.trust_env = False
		s.keep_alive = False
		r = s.get(PORTAL_URL, timeout=timeout)
		if r.status_code == 204:
			logging.debug('已经认证')
			return 'connected'
		else:
			return 'needs_auth'
	except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
		logging.warning('网络检测异常: %s', e)
		return 'unreachable'
	except Exception as e:
		logging.warning('网络检测未知异常: %s', e)
		return 'unreachable'


def login(user, passwd, timeout=DEFAULT_TIMEOUT):
	header = { 'User-Agent' : 'Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/51.0.2704.84 Safari/537.36' }
	formdata = dict()

	try:
		s = requests.session()
		s.trust_env = False
		s.keep_alive = False
		r = s.get(PORTAL_URL, timeout=timeout)
		if r.status_code == 204:
			logging.info('已经认证')
			return True
		else:
			match = re.search(r"self\.location\.href=['\"]([^'\"]+)['\"]", r.text)
			if match:
				request_auth_url = match.group(1)
				r = s.get(request_auth_url, timeout=timeout)
			else:
				logging.warning('认证页面未包含跳转脚本，尝试直接解析当前页面')
				if r.url != PORTAL_URL:
					logging.info('认证页面重定向到: %s', r.url)
			
			soup = BeautifulSoup(r.text, "html.parser")
			for inp in soup.find_all('input'):
				name = inp.get('name')
				if not name:
					continue
				formdata[name] = inp.get('value', '')

			formdata['userId'] = user
			formdata['password'] = passwd
			formdata['enableCookie'] = 'false'

			r = s.post('http://192.168.9.19/smp/webauthservlet', data=formdata, headers=header, timeout=timeout)
			result_text = BeautifulSoup(r.text, "html.parser").get_text(" ", strip=True)
			if '认证成功' in result_text:
				logging.info('认证成功')
				return True
			if '认证失败' in result_text:
				logging.error('认证失败')
				return False
			logging.warning('认证结果解析失败')
			return False
	except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
		logging.warning('认证请求失败（网络不可达）: %s', type(e).__name__)
		return False
	except Exception as e:
		logging.exception('认证过程异常')
		return False


def main_loop():
	config = load_config()
	user = config['user']
	password = config['password']
	interval = config.get('interval', 30)
	timeout = config.get('timeout', DEFAULT_TIMEOUT)
	
	logging.info('认证守护程序启动，检测间隔: %d秒', interval)
	
	last_state = None
	retry_count = 0
	consecutive_unreachable = 0
	
	while True:
		try:
			logging.debug('检测网络连接...')
			state = check_connection(timeout=timeout)
			
			if state == 'connected':
				if last_state != 'connected':
					if retry_count > 0:
						logging.info('网络状态变化: 已联网 (经过 %d 次重试)', retry_count)
					else:
						logging.info('网络状态变化: 已联网')
					retry_count = 0
					consecutive_unreachable = 0
				sleep_time = interval
			elif state == 'needs_auth':
				consecutive_unreachable = 0
				retry_count += 1
				if last_state != 'needs_auth':
					logging.info('网络状态变化: 需要认证，开始认证...')
				elif retry_count % 10 == 0:
					logging.info('仍未认证，已重试 %d 次...', retry_count)
				else:
					logging.debug('重试认证... (第 %d 次)', retry_count)
				login(user, password, timeout=timeout)
				sleep_time = interval
			else:  # unreachable
				consecutive_unreachable += 1
				retry_count += 1
				if last_state != 'unreachable':
					logging.info('网络状态变化: 网络不可达，等待网络恢复...')
				elif consecutive_unreachable % 10 == 0:
					logging.info('网络仍不可达，已等待 %d 次...', consecutive_unreachable)
				# 网络不可达时不尝试登录，使用指数退避
				sleep_time = min(interval * (2 ** min(consecutive_unreachable, 5)), MAX_BACKOFF)
				logging.debug('网络不可达，%d 秒后重试', sleep_time)
			
			last_state = state
			time.sleep(sleep_time)
		except Exception as e:
			logging.exception('主循环未预期异常')
			time.sleep(interval)


if __name__ == '__main__':
	try:
		main_loop()
	except KeyboardInterrupt:
		logging.info('程序被用户中断，正常退出')
	except Exception as e:
		logging.exception('程序异常退出')

