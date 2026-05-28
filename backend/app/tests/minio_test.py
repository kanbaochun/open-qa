from minio import Minio
from urllib3.exceptions import ResponseError
import argparse
import os
import json

parser = argparse.ArgumentParser()

parser.add_argument(
    '--local_path',
    type=str,
    default='/Users/zcy/code/2026/open-qa/backend/uploads/Dog.png'
)

parser.add_argument(
    '--minio_path',
    type=str,
    default='images/Dog.png'
)

ENV_TAG = os.environ.get("ENV_TAG", "development")

# MinIO 配置
if ENV_TAG == "production":
    MINIO_ENDPOINT = "smart-minio.prod.cai-inc.com"

    minioClient = Minio(
        endpoint=MINIO_ENDPOINT,
        access_key="admin",
        secret_key="GZRPMQFgVMjdYuKWQtjT",
        secure=False
    )

else:
    MINIO_ENDPOINT = "web-sucai-smart-minio.test.cai-inc.com"

    minioClient = Minio(
        endpoint=MINIO_ENDPOINT,
        access_key="admin",
        secret_key="gm0Hp7RMfhxQKiYaiUFkNXd",
        secure=False
    )


def download(local_path, minio_path, bucket_name="annotation"):
    try:
        data = minioClient.get_object(bucket_name, minio_path)

        with open(local_path, 'wb') as file_data:
            for d in data.stream(32 * 1024):
                file_data.write(d)

        print("download success")

    except ResponseError as err:
        print(err)


def upload(local_path, minio_path, bucket_name="open-qa"):

    # bucket 不存在则创建
    found = minioClient.bucket_exists(bucket_name)

    if not found:
        minioClient.make_bucket(bucket_name)
        print("Created bucket", bucket_name)
    else:
        print("Bucket", bucket_name, "already exists")

    # 上传文件
    minioClient.fput_object(
        bucket_name,
        minio_path,
        local_path,
    )

    print(
        local_path,
        "successfully uploaded as object",
        minio_path,
        "to bucket",
        bucket_name,
    )

    # 返回永久 URL
    url = get_public_url(bucket_name, minio_path)

    print("public url:", url)

    return url


def get_public_url(bucket_name, minio_path):
    """
    获取永久可访问 URL
    注意：
    1. bucket 必须是 public
    2. nginx / minio 必须允许公网访问
    """

    protocol = "http"

    return f"{protocol}://{MINIO_ENDPOINT}/{bucket_name}/{minio_path}"

def create_public_bucket(bucket_name):
    found = minioClient.bucket_exists(bucket_name)

    if not found:
        minioClient.make_bucket(bucket_name)
        print("Created bucket", bucket_name)
    else:
        print("Bucket already exists:", bucket_name)

    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": "*",
                "Action": [
                    "s3:GetObject"
                ],
                "Resource": [
                    f"arn:aws:s3:::{bucket_name}/*"
                ]
            }
        ]
    }

    minioClient.set_bucket_policy(
        bucket_name,
        json.dumps(policy)
    )

    print(f"Bucket {bucket_name} set to public read")


if __name__ == "__main__":

    # create_public_bucket("open-qa")

    args = parser.parse_args()

    url = upload(
        args.local_path,
        args.minio_path
    )

    print(url)