#!/usr/bin/python3
# -*- coding: UTF-8 -*-

import requests, os, log, time
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

TMDB_API = "https://api.themoviedb.org/3"

TMDB_API_TOKEN = os.getenv("TMDB_API_TOKEN")
TMDB_IMAGE_DOMAIN = os.getenv("TMDB_IMAGE_DOMAIN", "https://image.tmdb.org")
TMDB_PROXY = os.getenv("TMDB_PROXY")  # 代理地址，例如: http://127.0.0.1:7890

TMDB_API_HEADERS = {
    "accept": "application/json",
    "Authorization": "Bearer {}".format(TMDB_API_TOKEN),
}

TMDB_MEDIA_TYPES = {
    "Movie": "movie",
    "Episode": "tv",
}

TMDB_LANG = "zh-CN"


def _get_session_with_retry(proxies=None):
    """
    创建一个带有重试机制的 requests session
    
    Args:
        proxies (dict): 代理配置，例如: {'http': 'http://127.0.0.1:7890', 'https': 'http://127.0.0.1:7890'}
    
    Returns:
        requests.Session: 配置了重试机制的 session
    """
    session = requests.Session()
    retry_strategy = Retry(
        total=3,  # 总共重试3次
        backoff_factor=1,  # 重试间隔时间递增因子
        status_forcelist=[429, 500, 502, 503, 504],  # 遇到这些状态码时重试
        allowed_methods=["HEAD", "GET", "OPTIONS"]  # 允许重试的HTTP方法
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    
    # 配置代理
    if proxies:
        session.proxies.update(proxies)
        log.logger.debug(f"Using proxy: {proxies}")
    
    return session


def _safe_request(url, headers=None, timeout=10, max_retries=100):
    """
    带有重试机制的安全 HTTP 请求
    
    Args:
        url (str): 请求的 URL
        headers (dict): 请求头
        timeout (int): 超时时间(秒)
        max_retries (int): 最大重试次数(默认100次)
    
    Returns:
        requests.Response: 响应对象
        
    Raises:
        requests.exceptions.RequestException: 请求失败后抛出异常
    """
    # 配置代理
    proxies = None
    if TMDB_PROXY:
        proxies = {
            'http': TMDB_PROXY,
            'https': TMDB_PROXY
        }
        log.logger.debug(f"TMDB requests will use proxy: {TMDB_PROXY}")
    
    for attempt in range(max_retries):
        try:
            session = _get_session_with_retry(proxies=proxies)
            response = session.get(url, headers=headers, timeout=timeout, verify=True)
            response.raise_for_status()
            return response
        except (requests.exceptions.SSLError, requests.exceptions.ConnectionError) as e:
            error_type = "SSL" if isinstance(e, requests.exceptions.SSLError) else "Connection"
            log.logger.warning(f"TMDB API {error_type} error (attempt {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                wait_time = min((attempt + 1) * 2, 10)  # 递增等待时间: 2s, 4s, 6s, 8s, 10s (最大10秒)
                log.logger.info(f"Retrying in {wait_time} seconds...")
                time.sleep(wait_time)
            else:
                log.logger.error(f"TMDB API request failed after {max_retries} attempts.")
                raise
        except requests.exceptions.RequestException as e:
            log.logger.error(f"TMDB API request error: {e}")
            raise


def login():
    """
    Logs in to the TMDB API.

    Returns:
        tuple: A tuple containing a boolean value indicating the success of the login and an error message if login fails.
    """
    login_url = f"{TMDB_API}/authentication"
    try:
        _safe_request(login_url, headers=TMDB_API_HEADERS)
        log.logger.info("TMDB login successful.")
    except requests.exceptions.RequestException as e:
        log.logger.error(f"TMDB login failed. Current API token: {TMDB_API_TOKEN}")
        raise e


def search_media(media_type, name, year, max_retries=100):
    """
    在 TMDB API 中搜索电影或电视剧

    Args:
        media_type (str): 媒体类型，可选值为 'Movie' 或 'Episode'
        name (str): 要搜索的电影或电视剧名称
        year (int): 发行年份，-1 表示不限制年份
        max_retries (int): 空结果时的最大重试次数（默认：100）

    Returns:
        tuple: (结果列表, 错误信息)
            - list: 搜索结果字典列表
            - str: 错误信息，成功时为 None
    """
    # 转换媒体类型：Movie -> movie, Episode -> tv
    media_type = (
        TMDB_MEDIA_TYPES[media_type] if media_type in TMDB_MEDIA_TYPES else media_type
    )
    
    # 构建基础搜索 URL
    search_url = f"{TMDB_API}/search/{media_type}?query={name}&language={TMDB_LANG}&page=1"
    
    # 仅当年份有效时才添加 year 参数
    if year != -1:
        search_url += f"&year={year}"
    
    # 重试循环
    for attempt in range(max_retries):
        try:
            # 记录搜索 URL 用于调试
            log.logger.debug(f"TMDB 搜索 URL: {search_url}")
            
            # 发送请求
            response = _safe_request(search_url, headers=TMDB_API_HEADERS)
            json_data = response.json()
            results = json_data.get("results", [])
            
            # 仅在第一次尝试时记录响应统计信息
            if attempt == 0:
                log.logger.debug(
                    f"TMDB 搜索响应: total_results={json_data.get('total_results', 0)}, "
                    f"total_pages={json_data.get('total_pages', 0)}"
                )
            
            # 如果返回结果为空，则进行重试
            if not results:
                log.logger.warning(
                    f"TMDB 搜索返回空结果，名称: {name}, "
                    f"尝试次数: {attempt + 1}/{max_retries}"
                )
                if attempt < max_retries - 1:
                    # 计算等待时间（递增，最多10秒）
                    wait_time = min((attempt + 1) * 2, 10)
                    log.logger.info(f"{wait_time} 秒后重试...")
                    time.sleep(wait_time)
                    continue
                else:
                    # 达到最大重试次数后仍为空
                    log.logger.error(
                        f"TMDB 搜索在 {max_retries} 次尝试后仍返回空结果，名称: {name}"
                    )
                    return [], None
            
            # 成功找到结果，记录并返回
            log.logger.info(f"TMDB 搜索成功，找到 {len(results)} 个结果，名称: {name}")
            return results, None
            
        except requests.exceptions.RequestException as e:
            # 网络请求异常
            return (
                [],
                f"TMDB 搜索失败，名称: {name}，错误: 请检查网络连接或 API token: {e}",
            )
    
    # 所有重试都返回空结果
    return [], None


def get_external_ids(media_type, tmdb_id):
    """
    Fetches the external IDs for a given media type and TMDB ID.

    Args:
      media_type (str): The type of media (e.g., 'Movie', 'Episode').
      tmdb_id (int): The TMDB ID of the media.

    Returns:
      tuple: A tuple containing the response JSON and an error message (if any).
        - response_json (dict): The JSON response containing the external IDs.
        - error_message (str): An error message if the request fails, otherwise None.
    """
    media_type = (
        TMDB_MEDIA_TYPES[media_type] if media_type in TMDB_MEDIA_TYPES else media_type
    )
    external_ids_url = (
        f"{TMDB_API}/{media_type}/{tmdb_id}/external_ids?language={TMDB_LANG}"
    )
    try:
        response = _safe_request(external_ids_url, headers=TMDB_API_HEADERS)
        return response.json(), None
    except requests.exceptions.RequestException as e:
        return None, f"Failed to fetch external ids for TMDB ID {tmdb_id}. Error: {e}"


def get_movie_details(tmdb_id):
    """
    Fetches detailed information about a movie from TMDB.

    Args:
      tmdb_id (int): The TMDB ID of the movie.

    Returns:
      tuple: A tuple containing the response JSON and an error message (if any).
        - response_json (dict): The JSON response containing the movie details.
        - error_message (str): An error message if the request fails, otherwise None.
    """
    movie_details_url = f"{TMDB_API}/movie/{tmdb_id}?language={TMDB_LANG}"
    try:
        response = _safe_request(movie_details_url, headers=TMDB_API_HEADERS)
        return response.json(), None
    except requests.exceptions.RequestException as e:
        return None, f"Failed to fetch movie details for TMDB ID {tmdb_id}. Error: {e}"
    

def get_movie_poster(tmdb_id):
    """
    Fetches the poster URL for a movie from TMDB.

    Args:
      tmdb_id (int): The TMDB ID of the movie.

    Returns:
      tuple: A tuple containing the poster URL and an error message (if any).
        - poster_url (str): The URL of the movie poster.
        - error_message (str): An error message if the request fails, otherwise None.
    """
    movie_details, err_info = get_movie_details(tmdb_id)
    if movie_details:
        poster_path = movie_details.get("poster_path")
        if poster_path:
            poster_url = f"{TMDB_IMAGE_DOMAIN}/t/p/w500{poster_path}"
            return poster_url, None
        return None, f"No poster path found for movie {tmdb_id}."
    return None, err_info


def get_tv_season_details(tmdb_id, season_number):
    """
    Fetches detailed information about a specific season of a TV show from TMDB.

    Args:
      tmdb_id (int): The TMDB ID of the TV show.
      season_number (int): The season number.

    Returns:
      tuple: A tuple containing the response JSON and an error message (if any).
        - response_json (dict): The JSON response containing the season details.
        - error_message (str): An error message if the request fails, otherwise None.
    """
    tv_season_url = (
        f"{TMDB_API}/tv/{tmdb_id}/season/{season_number}?language={TMDB_LANG}"
    )
    try:
        response = _safe_request(tv_season_url, headers=TMDB_API_HEADERS)
        return response.json(), None
    except requests.exceptions.RequestException as e:
        return (
            None,
            f"Failed to fetch TV season details for season {season_number}. Error: {e}",
        )


def get_tv_season_poster(tmdb_id, season_number):
    """
    Fetches the poster URL for a specific season of a TV show from TMDB.

    Args:
      tmdb_id (int): The TMDB ID of the TV show.
      season_number (int): The season number.

    Returns:
      tuple: A tuple containing the poster URL and an error message (if any).
        - poster_url (str): The URL of the season poster.
        - error_message (str): An error message if the request fails, otherwise None.
    """
    season_details, err_info = get_tv_season_details(tmdb_id, season_number)
    if season_details:
        poster_path = season_details.get("poster_path")
        if poster_path:
            poster_url = f"{TMDB_IMAGE_DOMAIN}/t/p/w500{poster_path}"
            return poster_url, None
        return None, "No poster path found for TV {tmdb_id} season {season_number}."
    return None, err_info


def get_tv_episode_details(tmdb_id, season_number, episode_number):
    """
    Fetches detailed information about a specific episode of a TV show from TMDB.

    Args:
      tmdb_id (int): The TMDB ID of the TV show.
      season_number (int): The season number of the episode.
      episode_number (int): The episode number within the season.

    Returns:
      tuple: A tuple containing the response JSON and an error message (if any).
        - response_json (dict): The JSON response containing the episode details.
        - error_message (str): An error message if the request fails, otherwise None.
    """
    tv_episode_url = f"{TMDB_API}/tv/{tmdb_id}/season/{season_number}/episode/{episode_number}?language={TMDB_LANG}"
    try:
        response = _safe_request(tv_episode_url, headers=TMDB_API_HEADERS)
        return response.json(), None
    except requests.exceptions.RequestException as e:
        return (
            None,
            f"Failed to fetch TV episode details for S{season_number}E{episode_number}. Error: {e}",
        )


def get_movie_backdrop_path(tmdb_id):
    """
    Get the backdrop path for a movie based on its TMDB ID.

    Args:
        tmdb_id (int): The TMDB ID of the movie.

    Returns:
        tuple: A tuple containing the backdrop path (str) and an error message (str).
               If the backdrop path is found, the error message will be None.
               If the backdrop path is not found, the backdrop path will be None and the error message will contain the movie ID.
    """
    movie_details, err_info = get_movie_details(tmdb_id)
    if movie_details:
        backdrop_path = movie_details.get("backdrop_path")
        if backdrop_path:
            return f"{TMDB_IMAGE_DOMAIN}/t/p/w500{backdrop_path}", None
        return None, f"No backdrop path found for movie {tmdb_id}."
    return None, err_info


def get_tv_episode_still_paths(tmdb_id, season_number, episode_number):
    episode_details, err = get_tv_episode_details(tmdb_id, season_number, episode_number)
    if episode_details:
        still = episode_details.get("still_path")
        if still:
            return f"{TMDB_IMAGE_DOMAIN}/t/p/w500{still}", None
        return None, f"No stills found for TV {tmdb_id} S{season_number}E{episode_number}."