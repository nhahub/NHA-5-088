// FlightLens Power BI queries
// Each block is one query: Home > Get data > Blank query > Advanced editor, paste the block, then rename the query.
// Server localhost:5432, database flightlens, user powerbi_reader (read-only, can see the gold views only).


// ---------- Query name: Flights ----------
let
    Source = PostgreSQL.Database("localhost:5432", "flightlens"),
    vw_flights = Source{[Schema = "gold", Item = "vw_flights"]}[Data],
    Kept_columns = Table.SelectColumns(vw_flights, {
        "full_date", "year_month", "month_name", "day_name", "day_of_week",
        "carrier_name",
        "origin_code", "dest_code", "route_code",
        "distance_miles", "distance_group", "distance_group_order",
        "dep_hour",
        "dep_delay_min", "arr_delay_min",
        "flight_status", "cancellation_reason",
        "carrier_delay_min", "weather_delay_min", "nas_delay_min",
        "security_delay_min", "late_aircraft_delay_min",
        "dep_weather_category"
    }),
    // Weather at the departure airport; "No data" when the weather was not loaded for that hour
    Weather_known = Table.ReplaceValue(Kept_columns, null, "No data", Replacer.ReplaceValue, {"dep_weather_category"}),
    // Sort order for the weather category (Column tools > Sort by column > weather_order)
    Added_weather_order = Table.AddColumn(Weather_known, "weather_order", each
        if [dep_weather_category] = "Snow" then 1
        else if [dep_weather_category] = "Heavy rain" then 2
        else if [dep_weather_category] = "Rain" then 3
        else if [dep_weather_category] = "Strong wind" then 4
        else if [dep_weather_category] = "Dry" then 5
        else 6, Int64.Type)
in
    Added_weather_order


// ---------- Query name: Airports ----------
let
    Source = PostgreSQL.Database("localhost:5432", "flightlens"),
    vw_airport_daily = Source{[Schema = "gold", Item = "vw_airport_daily"]}[Data],
    Kept_columns = Table.SelectColumns(vw_airport_daily, {
        "airport_code", "airport_name", "city", "state_code", "state_name", "latitude", "longitude"
    }),
    One_row_per_airport = Table.Distinct(Kept_columns)
in
    One_row_per_airport


// ---------- Query name: DataHealth ----------
let
    Source = PostgreSQL.Database("localhost:5432", "flightlens"),
    vw_data_health = Source{[Schema = "gold", Item = "vw_data_health"]}[Data],
    Added_result = Table.AddColumn(vw_data_health, "result", each if [passed] then "Pass" else "Fail", type text)
in
    Added_result
