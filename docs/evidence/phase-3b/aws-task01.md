# Public AWS download for the training notebook

The AWS Open Data Registry lists the primary bucket `msd-for-monai` in `us-west-2` and documents access without an AWS account. The task object is `s3://msd-for-monai/Task01_BrainTumour.tar`. The notebook streams the equivalent anonymous HTTPS endpoint. A live anonymous HEAD request returned HTTP 200, a length of 7,608,266,240 bytes, and byte-range support. [AWS Open Data Registry](https://registry.opendata.aws/msd/) · [Task01 archive](https://msd-for-monai.s3-us-west-2.amazonaws.com/Task01_BrainTumour.tar)

```bash
aws s3 cp s3://msd-for-monai/Task01_BrainTumour.tar Task01_BrainTumour.tar --no-sign-request --region us-west-2
```

In Kaggle or Colab, set `DOWNLOAD_TASK01_FROM_AWS = True` in the optional cell. It streams the archive, keeps the archived manifest and training pairs, and sets `MSD` to their directory. The holdout file is still supplied separately. The streaming extraction and disabled path were verified with a small fixture. The 48 holdout pairs were obtained directly from the real archive using anonymous range reads. The complete optional cell download was not run in a hosted notebook.
