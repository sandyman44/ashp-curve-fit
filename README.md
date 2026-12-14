# Basic HA integration for the following purpose:
1. Read historical heat pump energy consumption and outside temperature data
2. Calculate a best fit curve and maintain that curve as more samples are added. By design any hourly reading with a heatpump energy consumption of 0, (it was off, for whatever reason) is excluded from the best fit.
3. Build a sensor that predicts the ashp energy usage over the next 48hrs, based on the historical data and the weather forecast
4. Make this available to predbat
5. Display what its doing in a HA dashboard

this integrations expects HA to have available the following
- a sensor recording outside temperature 
- a utility meter recording "the electrical energy in kwh used by the heat pump" which resets to 0 at midnight

how you do this is up to you... please do not ask.

Mine happen to be polled from what was originally an open-energy-monitor setup:
- SDM120 Modbus electricity meter sitting on the ASHP's circuit by an ESP32 with a modbus interface
- The heat pumps own temperature sensor (by the same modbus setup).
  
   how do to this is outside of scope of this integration, do not ask here.

# Intended behaviour
- Load ML calculations will no longer include ASHP load: LoadML numbers  will go down compared to any values that you had previously that include ASHP data. Load ML now tracks "everything but the ASHP and the cars"
- Predbat Load calculations will include the predicted ASHP load from this integration: use plan debug mode and Xload kwh column to see it.



# Install
1. Load the code into  
config/custom-components/ashp-curve-fit
and reload... should get a new integration.
2. Configure predbat to use it
   
    see predbat/apps.yaml in this repo for apps.yaml config additions.   

3. reload HA and predbat

# Also
- dashboards/ashp-dashboard.yaml
  example HA dashboard to visually show what its calculating and doing:
  see screenshot

<img width="1411" height="794" alt="image" src="https://github.com/user-attachments/assets/594ce871-0bc4-4818-bfa7-19bc50644db0" />
