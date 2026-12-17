echo on
e:
cd \tootBI
#set pic=Reo905.20261216_2.20003Z.17535338.5-0
set pic=Reo903.20261012_130002Z.2895.3-1.jpg
del /q debug.pics\%pic%*
copy %pic%* E:\BlueIris\Alerts /v
sh -x ./tootBI.sh %pic%.jpg "#test"

pause
