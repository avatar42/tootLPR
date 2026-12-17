"""
Posts the latest flagged picture in the Alerts folder to BI Mastodon account.
Note use 4 space instead of tab
"""
import sys
from common import runModels, dprint, readTextFile

class TootImg():

    def run(self, args):
        if len(args) < 2:
            print("USAGE: tootLpr image [tags]")
            print(" image like HV445.20240225_124754.13165.3.jpg")
            return 

        tags=""
        if len(args) > 2:
            tags = "@bi #biAlert #lpr "+ args[2]+ " "

        acct = "bi@dea42.social"
        # in order to check first to last
        models =["custom/RMRR", "custom/ipcam-general"]
        
        dprint(args[1])
        cfile="classes.lpr.txt"
        classes = readTextFile(cfile).splitlines()
        dprint("Read:./"+cfile)
        dprint(classes)
               
        filename = args[1]
        runModels(models,filename,classes,tags,acct)        

#########################################################


TootImg().run(sys.argv)
