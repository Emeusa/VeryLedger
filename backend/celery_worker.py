import sys

from app.tasks.parse_tasks import celery_app


if __name__ == "__main__":
    celery_app.start(argv=sys.argv[1:])
