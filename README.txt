使用方法：

依赖：requests、beautifulsoup4（bs4）

1) 安装依赖

Ubuntu/Debian（推荐，避免 PEP668 限制）：
sudo apt update
sudo apt install -y python3-requests python3-bs4

macOS：
python3 -m pip install -U pip
python3 -m pip install requests beautifulsoup4

Windows：
py -m pip install -U pip
py -m pip install requests beautifulsoup4

（国内网络可选清华镜像：在 pip 命令末尾加 `-i https://pypi.tuna.tsinghua.edu.cn/simple`）

2) 配置
cp config.example.json config.json

3) 运行

Linux/macOS：
python3 auth.py

Windows：
py auth.py

后台运行（Linux/macOS）：
nohup python3 auth.py > /dev/null 2>&1 &

日志文件：auth.log
