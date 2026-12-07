"""Estimate cube centre in base_link from its visible square top; calibrated overhead RGB."""
import cv2
import numpy as np

def cube_pose(top_corners_px, camera_matrix, distortion, base_from_camera):
    """Supply the four top-face corners in cyclic order, calibrated K, distortion, and T_base_cam."""
    pixels=np.asarray(top_corners_px,dtype=np.float64).reshape(4,2)
    half=.0125
    face=np.array([[-half,half,0],[half,half,0],[half,-half,0],[-half,-half,0]],np.float64)
    transform=np.asarray(base_from_camera,dtype=float)
    R_base = transform[:3,:3] if transform.shape == (4,4) else None
    if (R_base is None or not np.all(np.isfinite(transform))
            or not np.allclose(transform[3], [0,0,0,1], atol=1e-5)
            or not np.allclose(R_base.T @ R_base, np.eye(3), atol=1e-4)
            or not np.isclose(np.linalg.det(R_base), 1., atol=1e-4)):
        raise ValueError("invalid camera extrinsics")
    result=cv2.solvePnPGeneric(face,pixels,camera_matrix,distortion,flags=cv2.SOLVEPNP_IPPE_SQUARE)
    candidates=[]
    for rotation,translation in zip(result[1],result[2]):
        if translation[2,0]<=0: continue
        R=cv2.Rodrigues(rotation)[0]
        top=(transform@np.r_[translation.ravel(),1])[:3]
        normal=transform[:3,:3]@R[:,2]
        if normal[2]<0: normal=-normal
        if normal[2]<.8: continue
        projection=cv2.projectPoints(face,rotation,translation,camera_matrix,distortion)[0].reshape(4,2)
        error=float(np.sqrt(np.mean((pixels-projection)**2)))
        edge=transform[:3,:3]@R[:,0]
        if np.isfinite(error):
            candidates.append((error,top-half*normal,float(np.arctan2(edge[1],edge[0]))))
    if not candidates: raise ValueError("no valid top-face pose")
    return min(candidates,key=lambda item:item[0])

def detect_top_face(frame, hsv_ranges, roi_mask, area_limits):
    """Find a single convex quadrilateral in the calibrated overhead work area."""
    hsv=cv2.cvtColor(frame,cv2.COLOR_BGR2HSV)
    mask=np.zeros(frame.shape[:2],np.uint8)
    for low,high in hsv_ranges:
        mask |= cv2.inRange(hsv,np.asarray(low,np.uint8),np.asarray(high,np.uint8))
    mask=cv2.bitwise_and(mask,np.asarray(roi_mask,np.uint8))
    contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    candidates=[]
    for contour in contours:
        area=cv2.contourArea(contour)
        if not (area_limits[0]<=area<=area_limits[1]): continue
        corners=cv2.approxPolyDP(contour,.025*cv2.arcLength(contour,True),True)
        if len(corners)!=4 or not cv2.isContourConvex(corners): continue
        candidates.append(corners.reshape(4,2).astype(float))
    if len(candidates)!=1: raise ValueError('ambiguous or occluded cube face')
    return candidates[0]

def observe_cube(frame, calibration):
    pixels=detect_top_face(frame,calibration["hsv_ranges"],calibration["roi_mask"],
                           calibration["area_limits"])
    error,xyz,yaw=cube_pose(pixels,calibration["K"],calibration["distortion"],
                            calibration["base_from_camera"])
    tolerance = float(calibration["max_reprojection_px"])
    if not np.isfinite(tolerance) or tolerance <= 0:
        raise ValueError("invalid reprojection threshold")
    if not np.all(np.isfinite(xyz)) or not np.isfinite(yaw) or error>tolerance:
        raise ValueError("pose residual exceeds measured camera tolerance")
    return xyz,yaw