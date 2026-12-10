import time

import httpx

from app.net import checked


class Instagram:
    def __init__(self, client: httpx.Client, user_id: str, token: str, version="v23.0", sleep=time.sleep):
        self.client = client
        self.root = f"https://graph.facebook.com/{version}"
        self.user_id = user_id
        self.headers = {"Authorization": f"Bearer {token}"}
        self.sleep = sleep

    def request(self, method: str, path: str, **kwargs):
        response = checked(self.client.request(method, f"{self.root}/{path}",
                                              headers=self.headers, **kwargs))
        result = response.json()
        if "error" in result:
            raise RuntimeError("Instagram rejected request")
        return result

    def create_container(self, video_url: str, caption: str) -> str:
        from app.net import https_url

        https_url(video_url)
        return self.request("POST", f"{self.user_id}/media", data={
            "media_type": "REELS", "video_url": video_url,
            "caption": caption, "share_to_feed": "true",
        })["id"]

    def status(self, container_id: str) -> str:
        return self.request("GET", container_id, params={"fields": "status_code"})["status_code"]

    def wait_ready(self, container_id: str, attempts=60, interval=10):
        for _ in range(attempts):
            status = self.status(container_id)
            if status in ("FINISHED", "PUBLISHED"):
                return status
            if status in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"Instagram container {status}")
            self.sleep(interval)
        raise TimeoutError("Instagram container processing timed out")

    def publish(self, container_id: str) -> str:
        return self.request("POST", f"{self.user_id}/media_publish",
                            data={"creation_id": container_id})["id"]
