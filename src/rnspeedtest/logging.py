import RNS

def logInfo(msg):
    RNS.log(msg, level = 3)

def logWarn(msg):
    RNS.log(msg, level = 2)

def logFail(msg):
    RNS.log(msg, level = 1)

def logCrit(msg):
    RNS.log(msg, level = 0)
