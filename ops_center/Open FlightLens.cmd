@echo off
rem Opens the Ops Center in Microsoft Edge as an app window
start "" msedge --app="file:///%~dp0FlightLens_Ops_Center.html" --start-maximized --autoplay-policy=no-user-gesture-required
