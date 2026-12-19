from app.config import cfg
from app.workers.runner import process, tick
from celery import Celery

app = Celery("radar", broker=cfg.redis_url)
app.conf.update(
    task_ignore_result=True,
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    beat_schedule={"poll": {"task": "radar.tick", "schedule": 10.0}},
)


@app.task(name="radar.process")
def run_job(rid):
    process(rid)


@app.task(name="radar.tick")
def poll():
    for rid in tick():
        run_job.delay(rid)
