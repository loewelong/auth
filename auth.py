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

requests.adapters.DEFAULT_RETRIES = 5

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

def check_connection(timeout=DEFAULT_TIMEOUT):
	try:
		s = requests.session()
		s.trust_env = False
		s.keep_alive = False
		r = s.get(PORTAL_URL, timeout=timeout)
		if r.status_code == 204:
			logging.debug('已经认证')
			return True
		else:
			return False
	except Exception as e:
		logging.warning('网络检测异常: %s', e)
		return False


def login(user, passwd, timeout=DEFAULT_TIMEOUT):
	header = { 'User-Agent' : 'Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/51.0.2704.84 Safari/537.36' }
	formdata = dict()

	s = requests.session()
	s.trust_env = False
	s.keep_alive = False
	r = s.get(PORTAL_URL, timeout=timeout)
	if r.status_code == 204:
		logging.info('已经认证')
		return True
	else:
		# print(BeautifulSoup(r.text, "html.parser").prettify())
		# r = s.get('http://192.168.9.19/smp/webauthsuccessservlet');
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


def main_loop():
	config = load_config()
	user = config['user']
	password = config['password']
	interval = config.get('interval', 30)
	timeout = config.get('timeout', DEFAULT_TIMEOUT)
	
	logging.info('认证守护程序启动，检测间隔: %d秒', interval)
	
	last_connected = None
	retry_count = 0
	last_error_type = None
	
	while True:
		try:
			logging.debug('检测网络连接...')
			connected = check_connection(timeout=timeout)
			
			if connected != last_connected:
				if connected:
					if retry_count > 0:
						logging.info('网络状态变化: 已联网 (经过 %d 次重试)', retry_count)
					else:
						logging.info('网络状态变化: 已联网')
					retry_count = 0
					last_error_type = None
				else:
					logging.info('网络状态变化: 断网，开始认证...')
					login(user, password, timeout=timeout)
					retry_count = 1
			elif not connected:
				retry_count += 1
				if retry_count % 10 == 0:
					logging.info('仍未联网，已重试 %d 次...', retry_count)
				else:
					logging.debug('仍未联网，重试认证... (第 %d 次)', retry_count)
				login(user, password, timeout=timeout)
			
			last_connected = connected
			time.sleep(interval)
		except Exception as e:
			error_type = type(e).__name__
			if error_type == last_error_type:
				retry_count += 1
				if retry_count % 10 == 0:
					logging.warning('主循环异常持续中 (%s)，已重试 %d 次', error_type, retry_count)
			else:
				logging.exception('主循环异常')
				last_error_type = error_type
				retry_count = 1
			time.sleep(interval)


if __name__ == '__main__':
	try:
		main_loop()
	except KeyboardInterrupt:
		logging.info('程序被用户中断，正常退出')
	except Exception as e:
		logging.exception('程序异常退出')

