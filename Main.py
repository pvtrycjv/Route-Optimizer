import os
import itertools
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv


# ==========================================
# 1. CONFIGURATION
# ==========================================

load_dotenv()

API_KEY = os.getenv("GOOGLE_MAPS_API_KEY")

API_URL = (
    "https://routes.googleapis.com/"
    "distanceMatrix/v2:computeRouteMatrix"
)

MAX_LOCATIONS = 10


# ==========================================
# 2. GOOGLE MAPS: TRAVEL MATRIX
# ==========================================

def calculate_travel_matrix(locations, transport_mode):

    print("\nConnecting to Google Maps...")

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": API_KEY,
        "X-Goog-FieldMask": (
            "originIndex,destinationIndex,"
            "duration,distanceMeters,status,condition"
        )
    }

    points = [
        {"waypoint": {"address": address}}
        for address in locations
    ]

    body = {
        "origins": points,
        "destinations": points,
        "travelMode": transport_mode
    }

    # Use current traffic estimates when driving
    if transport_mode == "DRIVE":
        body["routingPreference"] = "TRAFFIC_AWARE"
        body["departureTime"] = (
            datetime.now(timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z")
        )

    # Public transport: calculate departures from now
    elif transport_mode == "TRANSIT":
        body["departureTime"] = (
            datetime.now(timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z")
        )

    response = requests.post(
        API_URL,
        headers=headers,
        json=body,
        timeout=120
    )

    response.raise_for_status()

    results = response.json()

    n = len(locations)

    time_matrix = [
        [float("inf")] * n for _ in range(n)
    ]

    distance_matrix = [
        [float("inf")] * n for _ in range(n)
    ]

    # Travelling from a location to itself takes zero time
    for i in range(n):
        time_matrix[i][i] = 0
        distance_matrix[i][i] = 0

    # Process Google's response
    for result in results:

        i = result["originIndex"]
        j = result["destinationIndex"]

        status_code = result.get(
            "status", {}
        ).get("code", 0)

        condition = result.get("condition")

        if status_code != 0 or condition != "ROUTE_EXISTS":
            print(
                f"No route: {locations[i]} -> {locations[j]}"
            )
            print("Google response:", result)
            continue

        # Check that both values exist
        if "distanceMeters" not in result or "duration" not in result:
            print("Incomplete route response:", result)
            continue

        seconds = float(
            result["duration"].removesuffix("s")
        )

        print("DEBUG - Full route result:", result)

        print("DEBUG - Full route result:", result)

        meters = result.get("distanceMeters")

        if meters is None:
            raise RuntimeError(f"Missing distanceMeters: {result}")

        if meters is None:
            raise RuntimeError(
                f"Google returned no distanceMeters for route {i} -> {j}. "
                f"Full response: {result}"
    )

        time_matrix[i][j] = seconds / 60
        distance_matrix[i][j] = meters / 1000

    # Check that Google returned all expected pairs
    if len(results) != n * n:
        raise RuntimeError(
            f"Incomplete matrix: expected {n*n} "
            f"results, received {len(results)}."
        )

    # Check for unreachable locations
    unreachable = []

    for i in range(n):
        for j in range(n):
            if i != j and time_matrix[i][j] == float("inf"):
                unreachable.append(
                    f"{locations[i]} -> {locations[j]}"
                )

    if unreachable:
        raise RuntimeError(
            "Some routes could not be calculated:\n"
            + "\n".join(unreachable)
        )

    print("Travel matrix calculated successfully!")

    return time_matrix, distance_matrix
    


# ==========================================
# 3. ROUTE OPTIMIZATION
# ==========================================

def optimize_route(
    time_matrix,
    start,
    return_to_start=False
):

    n = len(time_matrix)

    # All locations except the starting point
    remaining_stops = [
        i for i in range(n) if i != start
    ]

    best_route = None
    best_time = float("inf")

    # Test every possible sequence
    for order in itertools.permutations(remaining_stops):

        route = (start,) + order

        total_time = 0

        # Calculate travel time between consecutive stops
        for i in range(len(route) - 1):

            current = route[i]
            next_stop = route[i + 1]

            travel_time = time_matrix[current][next_stop]

            if travel_time == float("inf"):
                total_time = float("inf")
                break

            total_time += travel_time

        # Optionally return to the starting location
        if return_to_start and total_time != float("inf"):

            last_stop = route[-1]
            return_time = time_matrix[last_stop][start]

            if return_time == float("inf"):
                total_time = float("inf")
            else:
                total_time += return_time

        # Save the best valid route
        if total_time < best_time:

            best_time = total_time
            best_route = route

    if best_route is None:
        return None, float("inf")

    return list(best_route), best_time


# ==========================================
# 4. DISPLAY RESULTS
# ==========================================

def display_results(
    locations,
    route,
    time_matrix,
    distance_matrix,
    return_to_start,
    total_time
):

    print("\n" + "=" * 45)
    print("          OPTIMIZED ERRAND ROUTE")
    print("=" * 45)

    total_distance = 0

    for position, stop in enumerate(route):

        print(f"\n{position + 1}. {locations[stop]}")

        if position < len(route) - 1:

            next_stop = route[position + 1]

            minutes = time_matrix[stop][next_stop]
            km = distance_matrix[stop][next_stop]

            total_distance += km

            print(
                f"   | {minutes:.1f} minutes"
                f" | {km:.2f} km"
            )

    # Display the return journey
    if return_to_start:

        last_stop = route[-1]
        first_stop = route[0]

        minutes = time_matrix[last_stop][first_stop]
        km = distance_matrix[last_stop][first_stop]

        total_distance += km

        print(
            f"\nRETURN: {locations[first_stop]}"
            f"\n   | {minutes:.1f} minutes"
            f" | {km:.2f} km"
        )

    print("\n" + "=" * 45)
    print(f"TOTAL TRAVEL TIME: {total_time:.1f} minutes")
    print(f"TOTAL DISTANCE:    {total_distance:.2f} km")
    print("=" * 45)


# ==========================================
# 5. USER INPUT
# ==========================================

def get_locations():

    locations = []

    print("\nEnter your locations.")
    print("Use complete addresses, preferably with city.")
    print(f"You can enter between 2 and {MAX_LOCATIONS} locations.")

    while True:

        try:
            count = int(input("\nNumber of locations: "))

            if 2 <= count <= MAX_LOCATIONS:
                break

            print(f"Enter a number between 2 and {MAX_LOCATIONS}.")

        except ValueError:
            print("Please enter a valid number.")

    for i in range(count):

        while True:

            address = input(
                f"Location {i + 1}: "
            ).strip()

            if not address:
                print("Address cannot be empty.")
                continue

            if address.casefold() in [
                x.casefold() for x in locations
            ]:
                print("This location has already been entered.")
                continue

            locations.append(address)
            break

    return locations


def choose_starting_point(locations):

    print("\nChoose your starting location:")

    for i, address in enumerate(locations):
        print(f"{i + 1}. {address}")

    while True:

        try:
            choice = int(input("\nStarting location number: "))

            if 1 <= choice <= len(locations):
                return choice - 1

            print("Invalid location number.")

        except ValueError:
            print("Please enter a number.")


def choose_transport():

    print("\nChoose transportation:")
    print("1. Walking")
    print("2. Driving")
    print("3. Public transport")

    modes = {
        "1": "WALK",
        "2": "DRIVE",
        "3": "TRANSIT"
    }

    while True:

        choice = input("Your choice: ").strip()

        if choice in modes:
            return modes[choice]

        print("Please choose 1, 2 or 3.")


def choose_return():

    while True:

        answer = input(
            "\nReturn to starting point? (y/n): "
        ).strip().lower()

        if answer in ("y", "yes"):
            return True

        if answer in ("n", "no"):
            return False

        print("Please enter y or n.")


# ==========================================
# 6. MAIN PROGRAM
# ==========================================

def main():

    print("\n")
    print("=" * 45)
    print("       ERRAND ROUTE OPTIMIZER")
    print("=" * 45)

    if not API_KEY:
        print("\nERROR: Google Maps API key not found.")
        print("Check your .env file.")
        return

    locations = get_locations()

    start = choose_starting_point(locations)

    transport = choose_transport()

    return_home = choose_return()

    try:

        # Get travel times and distances
        time_matrix, distance_matrix = (
            calculate_travel_matrix(
                locations,
                transport
            )
        )

        # Find the optimal route
        route, total_time = optimize_route(
            time_matrix,
            start,
            return_home
        )

        # Display the itinerary
        if route is None:

            print(
                "\nNo complete route exists between "
                "all the selected locations."
            )

            print(
                "Check the addresses or transportation mode."
            )

            return

        display_results(
            locations,
            route,
            time_matrix,
            distance_matrix,
            return_home,
            total_time
        )

    except requests.exceptions.HTTPError as error:

        print("\nGoogle Maps API error:")
        print(error.response.text)

    except requests.exceptions.RequestException as error:

        print("\nConnection error:")
        print(error)

    except Exception as error:

        print("\nUnexpected error:")
        print(error)


if __name__ == "__main__":
    main()

