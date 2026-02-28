"""
Dynamic Balancing Device using ESP32-C3, ADXL335 accelerometer and rotation sensor
Collects data at 2000Hz with 1000 samples per array, performs synchronous detection
to extract amplitude and phase information for balancing purposes.
"""

import machine
import time
import math

# Pin configuration
ACCEL_PIN = machine.ADC(machine.Pin(0))  # ADXL335 connected to pin 0
ROTATION_PIN = machine.Pin(3, machine.Pin.IN)  # Rotation sensor on pin 3

# Sampling configuration
SAMPLING_FREQ = 2000  # Hz
SAMPLE_COUNT = 1000
SAMPLE_INTERVAL_US = int(1_000_000 / SAMPLING_FREQ)  # Microseconds between samples

class DynamicBalancer:
    def __init__(self, accel_pin, rotation_pin):
        self.accel_pin = accel_pin
        self.rotation_pin = rotation_pin
        self.accel_data = []
        self.rotation_edge_times = []
        
    def collect_data(self):
        """
        Collect accelerometer data synchronized with rotation sensor
        Returns: tuple of (accel_data, rotation_edge_times)
        """
        self.accel_data = []
        self.rotation_edge_times = []
        
        # Enable internal pull-up resistor for rotation sensor if needed
        # self.rotation_pin.init(mode=machine.Pin.IN, pull=machine.Pin.PULL_UP)
        
        # Track previous rotation state for edge detection
        prev_rotation_state = self.rotation_pin.value()
        start_time = time.ticks_us()
        current_sample = 0
        
        while current_sample < SAMPLE_COUNT:
            current_time = time.ticks_us()
            
            # Check for rotation sensor edge
            current_rotation_state = self.rotation_pin.value()
            if current_rotation_state != prev_rotation_state:
                if current_rotation_state == 1:  # Rising edge
                    self.rotation_edge_times.append(current_time - start_time)
                prev_rotation_state = current_rotation_state
            
            # Read accelerometer data
            accel_value = self.accel_pin.read()
            self.accel_data.append(accel_value)
            
            current_sample += 1
            
            # Wait for next sample time
            next_sample_time = start_time + (current_sample * SAMPLE_INTERVAL_US)
            while time.ticks_diff(next_sample_time, time.ticks_us()) > 0:
                pass  # Busy wait until next sampling moment
    
    def analyze_rotation_signal(self):
        """
        Analyze rotation signal to determine frequency and reference phase
        Returns: tuple of (frequency_hz, reference_phase_radians)
        """
        if len(self.rotation_edge_times) < 2:
            return 0, 0  # Not enough edges to determine frequency
        
        # Calculate period from consecutive rising edges
        periods = []
        for i in range(1, len(self.rotation_edge_times)):
            period_us = self.rotation_edge_times[i] - self.rotation_edge_times[i-1]
            if period_us > 0:  # Valid period
                periods.append(period_us)
        
        if not periods:
            return 0, 0
        
        avg_period_us = sum(periods) / len(periods)
        frequency_hz = 1_000_000 / avg_period_us
        
        # Determine reference phase based on first edge
        if self.rotation_edge_times:
            first_edge_time = self.rotation_edge_times[0]
            # Phase relative to start of acquisition
            reference_phase = 2 * math.pi * (first_edge_time / 1_000_000) * frequency_hz
            # Normalize phase to [-π, π]
            reference_phase = ((reference_phase + math.pi) % (2 * math.pi)) - math.pi
        else:
            reference_phase = 0
        
        return frequency_hz, reference_phase
    
    def synchronous_detection(self, frequency_hz, reference_phase):
        """
        Perform synchronous detection on accelerometer data
        Returns: tuple of (amplitude, phase_offset)
        """
        if not self.accel_data:
            return 0, 0
        
        # Calculate mean of accelerometer data for DC offset removal
        dc_offset = sum(self.accel_data) / len(self.accel_data)
        
        # Prepare reference signals for I and Q components
        i_sum = 0.0
        q_sum = 0.0
        
        for i, sample in enumerate(self.accel_data):
            # Remove DC offset
            corrected_sample = sample - dc_offset
            
            # Calculate reference angle for this sample
            sample_time = i * SAMPLE_INTERVAL_US / 1_000_000  # Convert to seconds
            reference_angle = 2 * math.pi * frequency_hz * sample_time + reference_phase
            
            # Calculate I and Q components
            i_component = corrected_sample * math.cos(reference_angle)
            q_component = corrected_sample * math.sin(reference_angle)
            
            i_sum += i_component
            q_sum += q_component
        
        # Normalize by number of samples
        i_avg = i_sum / len(self.accel_data)
        q_avg = q_sum / len(self.accel_data)
        
        # Calculate amplitude and phase
        amplitude = 2 * math.sqrt(i_avg**2 + q_avg**2)  # Factor of 2 for peak amplitude
        phase_offset = math.atan2(q_avg, i_avg)
        
        # Normalize phase to [-π, π]
        phase_offset = ((phase_offset + math.pi) % (2 * math.pi)) - math.pi
        
        return amplitude, phase_offset
    
    def get_average_acceleration(self):
        """
        Get average acceleration value over the sample period
        """
        if not self.accel_data:
            return 0
        return sum(self.accel_data) / len(self.accel_data)
    
    def run_measurement(self):
        """
        Run a complete measurement cycle
        Returns: dict with measurement results
        """
        print("Starting data collection...")
        self.collect_data()
        print(f"Collected {len(self.accel_data)} accelerometer samples")
        print(f"Detected {len(self.rotation_edge_times)} rotation edges")
        
        # Analyze rotation signal
        frequency_hz, reference_phase = self.analyze_rotation_signal()
        print(f"Rotation frequency: {frequency_hz:.2f} Hz")
        print(f"Reference phase: {math.degrees(reference_phase):.2f} degrees")
        
        # Perform synchronous detection
        amplitude, phase_offset = self.synchronous_detection(frequency_hz, reference_phase)
        print(f"Vibration amplitude: {amplitude:.2f}")
        print(f"Phase offset: {math.degrees(phase_offset):.2f} degrees")
        
        avg_accel = self.get_average_acceleration()
        print(f"Average acceleration: {avg_accel:.2f}")
        
        return {
            'frequency_hz': frequency_hz,
            'reference_phase_rad': reference_phase,
            'reference_phase_deg': math.degrees(reference_phase),
            'vibration_amplitude': amplitude,
            'phase_offset_rad': phase_offset,
            'phase_offset_deg': math.degrees(phase_offset),
            'average_acceleration': avg_accel,
            'sample_count': len(self.accel_data),
            'rotation_edges_detected': len(self.rotation_edge_times)
        }

# Main execution
def main():
    print("Initializing dynamic balancer...")
    
    # Create balancer instance
    balancer = DynamicBalancer(ACCEL_PIN, ROTATION_PIN)
    
    try:
        # Perform measurement
        results = balancer.run_measurement()
        
        print("\nMeasurement Results:")
        print(f"Rotation Frequency: {results['frequency_hz']:.2f} Hz")
        print(f"Vibration Amplitude: {results['vibration_amplitude']:.2f}")
        print(f"Phase Offset: {results['phase_offset_deg']:.2f}°")
        print(f"Average Acceleration: {results['average_acceleration']:.2f}")
        
        # Optional: Save raw data for analysis
        save_raw_data = False  # Set to True to save raw data
        if save_raw_data and hasattr(balancer, 'accel_data'):
            with open('raw_data.txt', 'w') as f:
                f.write(','.join(map(str, balancer.accel_data)))
            print("Raw data saved to raw_data.txt")
    
    except KeyboardInterrupt:
        print("\nMeasurement interrupted by user")
    except Exception as e:
        print(f"\nError during measurement: {e}")

if __name__ == "__main__":
    main()