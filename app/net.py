from urllib.parse import urlsplit

import httpx


class RemoteError(RuntimeError):
    pass


def checked(response: httpx.Response) -> httpx.Response:
    if response.is_error:
        raise RemoteError(f"Remote HTTP {response.status_code}")
    return response


def https_url(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError("A public HTTPS URL is required")
    return url


def download(client: httpx.Client, url: str, path, max_bytes: int = 250_000_000):
    https_url(url)
    size = 0
    with client.stream("GET", url, follow_redirects=True) as response:
        checked(response)
        https_url(str(response.url))
        with path.open("wb") as output:
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > max_bytes:
                    raise ValueError("Download exceeds configured limit")
                output.write(chunk)
    return path
