from datetime import datetime
import json
import os
import io
import shutil
import sys
import base64
from pathlib import Path
import glob
import re
import time
import traceback
from PIL import Image, ImageFont, ImageDraw
import requests
import logging
from toot import console, User, App, http, config
import cfg

testsRan = 0
testsSkipped = 0
testsFailed = 0
testsPassed = 0
testsWarned = 0
progressCnt = 0
startCnt = 0
startTime = datetime.now()
OLLAMA_URL = "http://localhost:11434/api/generate"

"""if cfg.debugPrintOn == "N" prints a '.' wrapped at maxProgressCnt columns"""

log = logging.getLogger('tootImg')
log.setLevel(logging.DEBUG)
handler = logging.FileHandler("tootBI.log")
formatter = logging.Formatter(
    "%(asctime)s : %(name)s  : %(funcName)s : %(levelname)s : %(message)s"
)
handler.setFormatter(formatter)
log.addHandler(handler)


def progressPrint():
    global progressCnt
    
    progressCnt += 1
    if progressCnt >= cfg.maxProgressCnt:
        sys.stdout.write('\r')
        progressCnt = 0
    sys.stdout.write('.')


"""single point to turn off all the debug messages or preappend a newline and reset progressCnt"""


def dprint(msg):
    global progressCnt
    if cfg.debugPrintOn == "Y":
        if progressCnt > 0:
            dprint(".")
            progressCnt = 0

    print(msg, flush=True)

"""log tests as skipped"""        


def skipped(msg, skipped):
    global testsSkipped
    
    testsSkipped += skipped
    dprint("Skipped " + str(skipped) + " " + msg)


"""if cfg.debugPrintOn == "Y" adds new line to log so progress dots do not make messages appear off screen""" 


def addNL():
    global progressCnt

    if progressCnt > 0:
        print("")
        progressCnt = 0


"""if failOnError == "Y" ends testing with message
if failOnError == "N" calls warn with msg"""


def fail(msg):
    global testsFailed
    
    addNL()
    testsFailed += 1
    if cfg.failOnError == "Y":
        raise ValueError("FAILED:" + msg)
    else:
        addNL()    
        print("\nFAILED:" + msg + "\n")


"""write msg to stderr"""


def warn(msg):
    global testsWarned
    
    addNL()    
    testsWarned += 1
#    sys.stderr.write("WARN:" + msg + "\n")
    print("\n" + msg + "\n")


"""if cfg.debugPrintOn == "Y" prints PASSED: msg otherwise a '.'"""


def passed(msg):
    global testsPassed
    
    testsPassed += 1
    if cfg.debugPrintOn == "Y":
        addNL()
        dprint("PASSED:" )
        dprint(str(msg))
    else:
        progressPrint()

    dprint("testsPassed:" + str(testsPassed))


""" Increment testsRan """


def incTestRan():
    global testsRan
    testsRan += 1
    dprint("testsRan:" + str(testsRan))


""" Get testsRan """


def getTestRan():
    global testsRan
    return testsRan


""" Get testsPassed """


def getTestsPassed():
    global testsPassed
    return testsPassed


""" Get testsSkipped """


def getTestsSkipped():
    global testsSkipped
    return testsSkipped


""" Get testsFailed """


def getTestsFailed():
    global testsFailed
    return testsFailed


""" Get testsSkipped """


def getTestsWarned():
    global testsWarned
    return testsWarned


""" Reset test counters """


def resetTestCnts(text=None):
    global testsRan
    global testsSkipped
    global testsFailed
    global testsPassed
    global testsWarned
    global startCnt

    startCnt = 0
    testsRan = 0
    testsSkipped = 0
    testsFailed = 0
    testsPassed = 0
    testsWarned = 0
    logStart(text)


def chkTestCnts(ran, passed, skipped, failed, warned):
    global testsRan
    global testsSkipped
    global testsFailed
    global testsPassed
    global testsWarned
    
    assertEqual("TestRan", ran, testsRan)
    assertEqual("TestsPassed", passed + 1, testsPassed)
    assertEqual("TestsSkipped", skipped, testsSkipped)
    assertEqual("TestsFailed", failed, testsFailed)
    assertEqual("TestsWarned", warned, testsWarned)
    if skipped > 0:
        dprint("\n" + str(skipped) + " skipped tests expected")
    if failed > 0:
        dprint("\n" + str(failed) + " failed tests expected")
    if warned > 0:
        dprint("\n" + str(warned) + " warned tests expected")


"""initialize vars for test counting and timing"""


def logStart(text=None):
    global startCnt
    global startTime
    global testsRan

    startCnt = testsRan
    dprint("startCnt:" + str(startCnt))
    startTime = datetime.now()
    if not text == None:
        dprint(text)


"""output info about the test set just run"""


def logEnd(text):
    global startCnt
    global startTime
    global testsRan
    global testsSkipped

    dprint("startCnt:" + str(startCnt))
    idx = text.rfind(' ')
    if idx == -1:
        print("\nRan " + str(testsRan - startCnt) + " " + text + " tests in " + str(datetime.now() - startTime))
        showTestReport()
    else:
        dprint("\n" + text + " in " + str(datetime.now() - startTime))
    # dprint("\nProcessed " + str(testsRan) + " mapping files, " + str(testsSkipped) + " could not be processed in " + str(datetime.now() - startTime))

"""if test is true run method
if test is false add tests to skip count."""


def logit(test, method, msg, skipCnt):
    if test: 
        method()
    else:
        skipped(msg, skipCnt)

"""if test is true call passed
if test is false call fail"""


def assertTrue(msg, test):
    incTestRan()
    if test:
        passed(msg)
    else:
        fail(msg)

"""if expected == found is true call passed
if expected == found is false call fail
"""


def assertEqual(msg, expected, found):
    incTestRan()
    if expected == found:
        passed(msg)
    else:
        fail(msg + ": expected:" + str(expected) + " but got:" + str(found))

"""if test is true call passed
if test is false call warn"""


def warnTrue(msg, test):
    incTestRan()
    if test:
        passed(msg)
    else:
        warn(msg)

"""send a command to DeepStack
:param testType: API part of URL that goes after v1/vision/ :class:`String` object.
:param data: (optional) Dictionary, bytes, or file-like object to send in the body of the :class:`Request`.
:param **kwargs: Optional arguments that ``request`` takes.
returns JSON object of response
"""


def doPost(url, data=None, **kwargs):
    """Sends a POST request, gets clean response and checks it for success

    :param url: URL for the new :class:`Request` object.
    :param data: (optional) Dictionary, bytes, or file-like object to send in the body of the :class:`Request`.
    :param **kwargs: Optional arguments that ``request`` takes.
    :return: :class:`Response <Response>` object
    :rtype: requests.Response
    """
    dprint("url:"+url)
    response = requests.post(url, data=data, **kwargs)
    dprint(url + " returned " + str(response.status_code))
    if response.status_code == 200:
        jres = response.json()
    # deserializes into dict and returns dict.
    # note needs this to clean up or will fail when reading some responses.
        jres = json.loads(json.dumps(jres))
        dprint("jres string = " + str(jres))
        return jres
    else:  # Since we have no json to return fake some up in case we are not failing on errors.
        return json.loads('{ "duration": 0, "predictions": [], "success": true }')


"""read in binary file and return"""


def readImageFile(fileName):
    return readBinaryFile(os.path.join(cfg.imgPath , fileName))


"""read in binary file and return"""


def readBinaryFile(filePath):
    return readFile(filePath, "rb")


"""read in binary file and return"""


def readTextFile(filePath):
    return readFile(filePath, "r")


"""read in binary file and return"""


def readFile(filePath, readType):
    incTestRan()
    # with closes on section exit
    if os.path.exists(filePath):
        with open(filePath, readType) as f:
            if f.mode == readType:
                data = f.read()
                passed(str(testsRan) + ":Reading " + filePath)
                return data
            else:
                skipped(str(testsRan) + ":Could not read " + filePath, 1)
    else:
        skipped(str(testsRan) + ":Could not find " + filePath, 1)
        
    return ""


def resize_image_bytes(image_path: str, max_side: int = 1024) -> bytes:
    with Image.open(image_path) as img:
        img = img.convert("RGB")
        img.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        return base64.b64encode(buf.getvalue()).decode()

"""Generate caption for image"""


def caption_image(filePath):
    dprint("captioning " + filePath )
    path = Path(filePath)
    # Read image as base64
    #with open(path, "rb") as f:
    #    img_b64 = base64.b64encode(f.read()).decode()
    img_b64 = resize_image_bytes(path, max_side=1024)
    # Call Ollama API
    #model = "llava-phi3"
    #model = "qwen3.5:4b"
    #model = "llava-phi3"
    #model = "minicpm-v4.5:8b"
    model = "gemma4:e4b"
    PROMPT = (
        "You are a security camera analyst. Describe what you see in this image "
        "in 2-3 sentences. Focus on: people, vehicles, packages, animals, and "
        "anything unusual. Start with the most important observation. Ignore timestamps. 400 characters maximum."
    )

    try:
        resp = requests.post(
            OLLAMA_URL,
            json={
                "model": model,
                "prompt": PROMPT,
                "images": [img_b64],
                "stream": False,
                "options": {
                    "num_ctx": 8192  # Increase from the default 4096
                }
            },
            timeout=120
        )
        if not resp.ok:
            print("Ollama error:", resp.status_code, resp.text)
        resp.raise_for_status()
        limit = 400
        description = " model:" + model + ":" + resp.json()["response"].strip()
        if len(description) > limit:
            description = description[:limit]

        return  description
    except requests.exceptions.ReadTimeout:
        return "caption image offline"


"""write list like classes.txt out"""


def writeList(path, filename, lines, mode="w"):
    if not os.path.isdir(path):
        os.makedirs(path)
    with open(os.path.join(path, filename), mode) as fout:
        if fout.mode == mode:
            for line in lines:
                fout.write(line + "\n")
        else:
            raise ValueError("FAILED to write to " + os.path.join(path , filename))

""" read the classes.txt file in folder and return lines as a list.
If classes.txt does not exist, returns empty list
"""


def readClassList(folder):
    rtn = readTextFile(os.path.join(folder , "classes.txt"))
    if rtn == "":
        return []
    else:
        return rtn.splitlines()

"""add an image filename and object's confidence to to a list file named objName+".lst.txt" in the debug files folder 
so we can easily find files with objects of a type or no objects in them"""


def appendDebugList(objName, filename, confidence):
    with open(os.path.join(cfg.debugPath, objName + ".lst.txt"), "a") as fout:
        if fout.mode == "a":
                fout.write(filename + " " + str(confidence) + "\n")
        else:
            raise ValueError("FAILED to write to " + os.path.join(cfg.debugPath , objName + ".lst.txt"))


"""remove all the old debug files in cfg.debugPath"""


def clearDebugPics():
    clearFolder(cfg.debugPath)

    
"""remove all the files in folder"""


def clearFolder(folder):
    try:
        shutil.rmtree(folder)
        os.mkdir(folder)
    except OSError as e:
        warn("Error: %s : %s" % (folder, e.strerror))


def clearDebugLists():
    try:
        for fn in os.listdir(cfg.debugPath):
            if fn.endswith(".lst.txt"):
                os.remove(os.path.join(cfg.debugPath, fn)) 
    except OSError as e:
        warn("Error: %s : %s" % (cfg.debugPath, e.strerror))


"""Quick test that the server is up."""


def serverUpTest():
    logStart()
    response = requests.get(cfg.dsUrl)
    if not response.status_code == 200:
        raise ValueError("FAILED:DeepStack respond with:" + str(response.status_code))

    logEnd("server up")


""" generate a map file path from the folder and imgName by swapping the extension with '.txt' """


def getMapFileName(folder, imgName):
    idx = imgName.rfind('.')
    return os.path.join(folder, imgName[0:idx] + ".txt")


""" Get the names of all the image files in folder """


def getImgNames(folder):
        return getfileNames(folder, cfg.includedExts)


""" Get the names of all the files in folder with an extension in includedExts """


def getfileNames(folder, includedExts=cfg.includedExts):
        imgNames = [fn for fn in os.listdir(folder)
        if any(fn.endswith(ext) for ext in includedExts)]
        return imgNames


def genMap(fromFolder, toFolder):
    with open(os.path.join(toFolder, "classes.map.txt"), "w") as fout:
        if fout.mode == "w":
            fromClasses = readClassList(os.path.join(fromFolder, "classes.txt"))  
            toClasses = readClassList(os.path.join(toFolder, "classes.txt"))  
            clsOut = []
            for index in range(len(fromClasses)):
                name = fromClasses[index]
                if not name in toClasses:
                    toClasses.append(name)
                
                clsOut.append(toClasses.index(name))    
                srcdId = newClasses.index(name)
                self.idxMap[srcdId] = clsOut.index(name)
                line = "Mapping:" + str(srcdId) + ":" + name + " used " + str(self.clsCnt[index]) + " times to " + str(self.idxMap[srcdId]) + ":" + clsOut[self.idxMap[srcdId]]
                passed(line)
                fout.write(line + "\n")
    return clsOut

""" Check the number of files of a type are in folder
Pass [] as includedExts to look at all files.
"""


def chkFileCnt(folder, includedExts, expectedCnt):
    if len(includedExts) > 0: 
        imgNames = [fn for fn in os.listdir(folder)
        if any(fn.endswith(ext) for ext in cfg.includedExts)]
        return imgNames
    else:
        imgNames = os.listdir(folder)
       
    assertEqual("Files in " + folder + ":\n" + str(imgNames) + "\n", expectedCnt, len(imgNames)) 


""" Compare generated map file for imgFilename in srcFolder with saved expected file in expectedFolder """


def compareMapFiles(srcFolder, expectedFolder, imgFilename):
    gennedMap = getMapFileName(srcFolder, imgFilename)
    assertTrue("No generated map found for " + imgFilename, os.path.exists(gennedMap))
    createdData = readTextFile(gennedMap).splitlines()
    expectedMap = getMapFileName(expectedFolder, imgFilename)
    assertTrue("No expected map found for " + imgFilename, os.path.exists(gennedMap))
    expectedData = readTextFile(expectedMap).splitlines()
    for index in range(len(expectedData)):
        assertEqual("Map data mismatch", expectedData[index], createdData[index])


""" Compare generated file with saved expected file """


def compareTextFiles(createdFilePath, expectedFilePath):
    assertTrue("No generated file found " + createdFilePath, os.path.exists(createdFilePath))
    createdData = readTextFile(createdFilePath)
    assertTrue("No expected file found " + expectedFilePath, os.path.exists(expectedFilePath))
    expectedData = readTextFile(expectedFilePath)
    assertEqual("Map data", expectedData, createdData)

"""If savePath != None Save the cropped image that was found by object detection.
if mergePath != None the marks up image with rectangle around and label on found object
Mainly for checking extra objects found in tests. """


def saveFound(item, imgPath, savePath=None, mergePath=None):
    image = Image.open(imgPath).convert("RGB")
    y_max = int(item["y_max"])
    y_min = int(item["y_min"])
    x_max = int(item["x_max"])
    x_min = int(item["x_min"])
    # Save the cropped image that was found by object detection.
    if not savePath == None:
        cropped = image.crop((x_min, y_min, x_max, y_max))
        cropped.save(savePath)
        
    # highlight found object on debug image
    if not mergePath == None:
        if os.path.exists(mergePath):
            image = Image.open(mergePath).convert("RGB")
            labelImg(mergePath, image, item["label"], x_min, y_min, "green", x_max, y_max)
            
    return image.size


def labelImg(mergePath, image, text, x_min, y_min, color="black", x_max=-1, y_max=-1):

        draw = ImageDraw.Draw(image)
        if x_max > -1 and y_max > -1:
            # xy – Two points to define the bounding box. Sequence of either [(x0, y0), (x1, y1)] or [x0, y0, x1, y1]. The second point is just outside the drawn
            draw.rectangle((x_min, y_min, x_max, y_max), fill=None, outline=color)

        font = ImageFont.truetype("arial", size=20)
        # get text size
        draw.text((x_min, y_min), text, font=font, fill=color)
        image.save(mergePath)
        
        return image

"""If savePath != None Save the cropped image that was mapped in training file.
Mainly for checking missed objects found in tests. """


def saveExpected(data, imgPath, savePath=None, mergePath=None, text=""):
    image = Image.open(imgPath).convert("RGB")
    w, h = image.size

    # Object ID    x_center    y_center    x_width    y_height
    xy = data.split()
    x_center = float(xy[0]) * w
    y_center = float(xy[1]) * h
    x_width = float(xy[2]) * w
    y_height = float(xy[3]) * h
    y_max = int(y_center + y_height / 2)
    y_min = int(y_center - y_height / 2)
    x_max = int(x_center + x_width / 2)
    x_min = int(x_center - x_width / 2)
    # Save the cropped image that was found by object detection.
    if not savePath == None:
        cropped = image.crop((x_min, y_min, x_max, y_max))
        cropped.save(savePath)
        
    # highlight found object on debug image
    if not mergePath == None:
        if os.path.exists(mergePath):
            image = Image.open(mergePath).convert("RGB")

        labelImg(mergePath, image, text, x_min, y_min, "red", x_max, y_max)
        
    return image.size


"""to help with debug and tweaking of maps update the class lists for debugPath and lableImg"""


def saveLabels2labelImgData(classList):
    writeList(cfg.debugPath , "classes.txt", classList)

    if os.path.exists(cfg.labelImgData):
        writeList(cfg.labelImgData , "predefined_classes.txt", classList)
        writeList(cfg.labelImgData , "predefined_classes." + cfg.trainedName + ".txt", classList)

"""
Creates path if needed
Throws ValueError if path already exists and is not a folder
"""        


def mkdirs(path):
    if not os.path.exists(path):
        os.makedirs(path)
    if not os.path.isdir(path):
        raise ValueError(path + " exists and is not a folder!")

"""
Moves or copies as allowed srcFile to dstFolder
Creates dstFolder if needed
Note throws Error if file already exists and overwrite is not True
"""        


def mv(srcFile, dstFolder, overwrite=None):
    mkdirs(dstFolder)
    if (overwrite):
        dstFolder = os.path.join(dstFolder, shutil._basename(srcFile))
    shutil.move(srcFile, dstFolder)

"""
Show cfg options being used
"""        


def showcfg():
    print("Using folders:")
    print("trainPath:" + cfg.trainPath)
    print("testPath:" + cfg.testPath)
    print("validPath:" + cfg.validPath)
    print("labeled:" + cfg.labeled)
    print("unlabeled:" + cfg.unlabeled)
    print("newPicPath:" + cfg.newPicPath)
    print("debugPath:" + cfg.debugPath)
    print("\nimgPath:" + cfg.imgPath)
    print("labelImgData:" + cfg.labelImgData)
    
    print("\nUsing options:")
    print("dsUrl:" + cfg.dsUrl)
    print("mode:" + cfg.mode) 
    print("trainedName:" + cfg.trainedName) 
    print("maxProgressCnt:" + str(cfg.maxProgressCnt))
    print("debugPrintOn:" + cfg.debugPrintOn)
    print("saveDebugPics:" + cfg.saveDebugPics)
    print("failOnError:" + cfg.failOnError)
    print("min_confidence:" + str(cfg.min_confidence))
    print("includedExts:" + str(cfg.includedExts))
    print("tests2Run:" + str(cfg.tests2Run)) 

"""
Sets trainPath to path and sets testPath, vaildPath, labeled, unlabeled and debugPath relative to it.
Effectively changes from using the deepstack folder to a models folder.
if newPath is not empty then sets paths relative to it instead.
"""        


def setPaths(path="", newPath=""): 
    if len(path) > 0:
        cfg.trainPath = path.replace("\\", "/")
    
    if len(newPath) > 0:
        newPath = newPath.replace("\\", "/")
        if not newPath.endswith("/"):
            newPath = newPath + "/"
        cfg.newPicPath = newPath
        cfg.trainPath = os.path.join(newPath, "../train")
        mkdirs(cfg.trainPath)
    
    if not cfg.trainPath.endswith("/"):
        cfg.trainPath = cfg.trainPath + "/"
        
    if not cfg.trainPath.endswith("train/"):
        cfg.trainPath = os.path.join(cfg.trainPath, "train/")
    
    if not os.path.exists(cfg.trainPath):
        raise ValueError(cfg.trainPath + " does not exist")
    
    cfg.testPath = cfg.trainPath.replace("train/", "test/")
    mkdirs(cfg.testPath)
    cfg.validPath = cfg.trainPath.replace("train/", "valid/")
    mkdirs(cfg.validPath)
    cfg.labeled = cfg.trainPath.replace("train/", "labeled/")
    mkdirs(cfg.labeled)
    cfg.unlabeled = cfg.trainPath.replace("train/", "unlabeled/")
    mkdirs(cfg.unlabeled)
    cfg.debugPath = cfg.trainPath.replace("train/", "debug.pics/")  
    mkdirs(cfg.debugPath)
    
    if cfg.debugPrintOn == "Y":
        showcfg()
    
"""
Check toPath ends with subFolder
if not adds subFolder to toPath
Then creates toPath if needed.
"""


def genFolder(toPath, subFolder):
    if not toPath.endswith("/"):
        toPath = toPath + "/"
        
    if not subFolder.endswith("/"):
        subFolder = subFolder + "/"
        
    if not toPath.endswith(subFolder):
        toPath = os.path.join(toPath, subFolder)
    
    if not os.path.exists(toPath):
        os.mkdir(toPath)
        
    return toPath

""" If fout is not None write test report summary to a file
Otherwise to the screen
"""


def showTestReport(fout=None):
    if fout == None:
        print("")
        otherPassed = testsRan - testsPassed - testsWarned - testsFailed
        print("Of " + str(testsRan + testsSkipped) + " tests")
        print(" Ran:" + str(testsRan))
        print(" Skipped:" + str(testsSkipped))
        print(" Passed:" + str(testsPassed + otherPassed))
        print(" Warnings:" + str(testsWarned))
        print(" Failed:" + str(testsFailed))
    else:
        fout.write("\n")
        fout.write("Of " + str(testsRan + testsSkipped) + " tests\n")
        fout.write(" Ran:" + str(testsRan) + "\n")
        fout.write(" Skipped:" + str(testsSkipped) + "\n")
        fout.write(" Passed:" + str(testsPassed) + "\n")
        fout.write(" Warnings:" + str(testsWarned) + "\n")
        fout.write(" Failed:" + str(testsFailed) + "\n")


""" Do dection of image and if an item of the expected types is found post it
"""

def detect(color, testtype, filePath, srcImg, mergeImg, classes, tags, acct):
    min_confidence = 70
    filename = os.path.basename(filePath)
    print("Checking " + filePath + " with " + cfg.dsUrl + "v1/vision/" + testtype)

    ## Send to DeepStack
    response = doPost(cfg.dsUrl + "v1/vision/" + testtype, files={"image":srcImg,"min_confidence": "0."+str(min_confidence)})
    print(cfg.dsUrl + " returned " + str(response))
    tidx = testtype.rfind('/')
    if tidx > 0:
        testtype = testtype[tidx + 1:]

    ## Nothing found
    if (len(response["predictions"]) == 0):
        print("nothing found")
        return None
   
    idx = filename.rfind('.')

    outfile = cfg.debugPath + filename[0:idx] + ".labeled" + filename[idx:]
    dprint(outfile)
    ## Double check we have not done this one and the stamp changed or something else weird happened.
#        if os.path.exists(outfile):
#            print("Already posted:"+ outfile + "=" + time.strftime('%d %b %Y %H:%M:%S', time.localtime(os.path.getmtime(outfile))))
#            return None
    mode="w"
    cnt=0
    foundPlate=False
    description  = tags + " #" + testtype
    for item in response["predictions"]:
        if "plate" in item["label"]:
            foundPlate = True
            print("found:"+item["label"])
        else:
##mouse,bird,cat,horse,sheep,cow,elephant,bear,zebra,giraffe,pig,raccoon,coyote,squirrel,bunny,cat_black,cat_grey,cat_orange,cat_tort,cat_calico,cow,deer,opossum
            try:
                idx = classes.index(item["label"])
            except ValueError:
                dprint("Filtering out:" + str(item["label"]))
                continue
        
        confidence = round(float(item["confidence"]) * 100, 2)
        if confidence < min_confidence:
            errfile =  filename[0:idx] + ".err"
            with open(os.path.join(cfg.debugPath, errfile), mode) as fout:
                if fout.mode == mode:
                    fout.write(str(response) + "\n")
                else:
                    raise ValueError("FAILED to write to " + os.path.join(path , filename))
            continue

            
        ## generate labeled pic
        y_max = int(item["y_max"])
        y_min = int(item["y_min"])
        x_max = int(item["x_max"])
        x_min = int(item["x_min"])
        labelImg(outfile, mergeImg, item["label"] + ":" + testtype, x_min, y_min, color , x_max, y_max)

        # Object ID    x_center    y_center    x_width    y_height
        description  = description + " #" + str(item["label"]) + " " + str(confidence) + "%"    
        cnt = cnt + 1

    print("description:"+description)
    if cnt == 0:
        print("no items with enough confidence found")
        return None        

    if not foundPlate:
        print("no plate found amoung confidence objects")
        description  = description + " No plate seen "           
        #return None        

    else:
        with open(filePath, 'rb') as fp:
            lresponse = requests.post(
                f'{cfg.lprUrl}',
                files=dict(upload=fp),
            )
            print(cfg.lprUrl + " returned " + str(lresponse)+ ":" + str(lresponse.status_code))
            if lresponse.status_code == 200:
                jres = lresponse.json()
                print("raw:"+str(jres))
              
                # deserializes into dict and returns dict.
                # note needs this to clean up or will fail when reading some responses.
                jres = json.loads(json.dumps(jres))
                dprint("jres string = " + str(jres))

                print("After load:" + str(jres))
                print("success:" + str(jres["success"]))
                if ("True" in  str(jres["success"]) and len(jres["predictions"]) > 0):
                    print("predictions:"+str(jres["predictions"]))
                    for litem in jres["predictions"]:
                        print("litem:"+str(litem))
                        confidence = round(float(litem["confidence"]) * 100, 2)                            
            
                    # Object ID    x_center    y_center    x_width    y_height                      
                        description  = description + " #plate #" + str(litem["plate"]) + " " + str(confidence) + "%"           

                else:  # Since we have no json to return fake some up in case we are not failing on errors.
                    print("code:"+str(jres["code"]))
                    description  = description + " #code #" + str(jres["code"])           
                    
            else:  # Since we have no json to return fake some up in case we are not failing on errors.
                print("description:"+description)
                description  = description + " #code #" + str(lresponse.status_code)           

            print("description:"+description)
            if False: # not currently detecting anything
                cresponse = requests.post(
                    f'{cfg.ocrUrl}',
                    files=dict(upload=fp),
                )
                print(cfg.ocrUrl + " returned " + str(cresponse))
                if cresponse.status_code == 200:
                    jres = cresponse.json()
                  
                    # deserializes into dict and returns dict.
                    # note needs this to clean up or will fail when reading some responses.
                    jres = json.loads(json.dumps(jres))
                    dprint("jres string = " + str(jres))

                    print(jres)
                    if (len(jres["predictions"]) > 0):
                        print(jres)
                        for litem in jres["predictions"]:
                            print(str(litem))
                            confidence = round(float(litem["confidence"]) * 100, 2)                            
                
                        # Object ID    x_center    y_center    x_width    y_height                      
                            description  = description + " #text #" + str(litem["text"]) + " " + str(confidence) + "%"           
                        
                else:  # Since we have no json to return fake some up in case we are not failing on errors.
                    jres = response.json()
                    description  = description + " #text #" + str(cresponse.status_code) + " " + str(confidence) + "%"           

    print("Adding description to :"+ description)
    caption = caption_image(filePath)

    ## Send result to Mastodon
    description  = caption + "\n" + description + "\n" + filename
    print("Sending description:"+ description)
    args = []
    args.append("--debug")
    args.append("--verbose")
    args.append("-d")
    args.append(description)
    args.append("-m")
    args.append(outfile)
    args.append(description)
    user, app = config.get_user_app(acct)
    #console.run_command(app, user, 'post', args)
    rawfile = cfg.debugPath + filename[0:idx] + "."+ filename[idx:]
    rawimg = Image.open(filePath).convert("RGB")
    rawimg.save(rawfile)
    ## return file to let caller know we found a good one.
    return  outfile   


""" Run the file against each model in the list until it finds something from its class list in one.
"""

def runModels(models,filename,classes,tags,acct):
    try:
        dprint(filename)
        dprint(os.stat(filename))
        mergeimg = Image.open(filename).convert("RGB")
        srcimg = readBinaryFile(filename)
        for model in models:
            outfile = detect('cyan', model, filename, srcimg, mergeimg,classes,tags,acct)
            if outfile:         
                print ("marked up file written to " + outfile)
                lastrun=os.path.getmtime(filename)
                if os.path.getmtime(outfile) - lastrun > 43200:
                    print("Bumped lastrun from "+ time.strftime('%d %b %Y %H:%M:%S', time.localtime(lastrun)))
                    lastrun = lastrun + 43200
                    
                os.utime(cfg.debugPath,(lastrun,lastrun))
                print("Lastrun set to "+ time.strftime('%d %b %Y %H:%M:%S', time.localtime(lastrun)))
                break

    except Exception as inst:
        print("Exception:"+ str(inst))
        traceback.print_exc()
    return
    
            