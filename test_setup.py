import cv2
import pandas
import numpy
import matplotlib
from ultralytics import YOLO

print("OpenCV version:", cv2.__version__)
print("pandas version:", pandas.__version__)

model = YOLO("yolov8n.pt")   # downloads the small model the first time
print("YOLO loaded OK")


