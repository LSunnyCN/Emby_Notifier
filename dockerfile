FROM python:3.11-alpine3.18

LABEL maintainer="Xu@nCh3n"

ENV TZ=Asia/Shanghai LANG=zh_CN.UTF-8 PYTHONUNBUFFERED=1

EXPOSE 38226

WORKDIR /usr/src/myapp

COPY . /usr/src/myapp/

RUN set -eux && \
        sed -i 's/dl-cdn.alpinelinux.org/mirrors.tuna.tsinghua.edu.cn/g' /etc/apk/repositories && \
        apk --no-cache update && \
        python3 -m pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple requests colorlog aiohttp -q; 

ENTRYPOINT ["python3"]
CMD ["/usr/src/myapp/main.py"]