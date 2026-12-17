echo on
e:
cd \tootBI
set pic=Reo903.20261019_130014Z.6355044.3-1
del /q debug.pics\%pic%*
copy %pic%* E:\BlueIris\Alerts /v
sh -x ./tootLPR.sh %pic%.jpg "#test"

pause
