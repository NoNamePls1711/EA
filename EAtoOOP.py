import MetaTrader5 as mt5
import time
from multiprocessing import Process

# ------------------------------------------------------------------
# PART 1: The OOP (Object-Oriented) Grid EA Class
# ------------------------------------------------------------------
class GridTraderEA:
    """
    นี่คือ 'พิมพ์เขียว' (Class) สำหรับ Grid EA หนึ่งตัว
    มันห่อหุ้ม logic และ state ทั้งหมดไว้ข้างใน
    """
    def __init__(self, symbol, timeframe, lot_size, grid_spacing_pips, magic_number):
        # --- Settings ---
        self.symbol = symbol
        self.timeframe = timeframe
        self.lot_size = lot_size
        self.magic = magic_number
        self._point = 0.00001 # Default point
        self.grid_spacing = 0 # Will be set in start_connection
        self.grid_spacing_pips = grid_spacing_pips
        
        # --- State ---
        self._running = True
        self._last_bar_time = 0
        print(f"[{self.symbol}] EA object created with Magic {self.magic}")

    def _get_symbol_info(self):
        """Helper to get point and digits"""
        info = mt5.symbol_info(self.symbol)
        if info:
            self._point = info.point
            self.grid_spacing = self.grid_spacing_pips * self._point
            print(f"[{self.symbol}] Point set to: {self._point}, Grid Spacing: {self.grid_spacing}")
            return True
        print(f"[{self.symbol}] Failed to get symbol info.")
        return False

    def start_connection(self):
        """
        Each process MUST initialize its own connection to MT5.
        """
        if not mt5.initialize():
            print(f"[{self.symbol}] initialize() failed, error code =", mt5.last_error())
            return False
        
        if not self._get_symbol_info():
            mt5.shutdown()
            return False
            
        print(f"[{self.symbol}] MT5 connected and symbol info loaded.")
        return True

    def stop_connection(self):
        """Closes the MT5 connection"""
        mt5.shutdown()
        print(f"[{self.symbol}] MT5 disconnected.")

    def _check_for_new_bar(self):
        """Checks if a new bar has formed to avoid running logic on every tick"""
        rates = mt5.copy_rates_from_pos(self.symbol, self.timeframe, 0, 1)
        if not rates:
            return False
            
        current_bar_time = rates[0][0] # time
        if current_bar_time > self._last_bar_time:
            self._last_bar_time = current_bar_time
            return True
        return False

    def _manage_grid(self):
        """
        !!! นี่คือหัวใจของ EA !!!
        คุณต้องใส่ LOGIC การเทรด Grid ของคุณไว้ตรงนี้
        """
        
        # 1. Get current price
        tick = mt5.symbol_info_tick(self.symbol)
        if not tick:
            return

        # 2. Get all open positions for this EA
        positions = mt5.positions_get(symbol=self.symbol, magic=self.magic)
        if positions is None:
            print(f"[{self.symbol}] Failed to get positions, error: {mt5.last_error()}")
            return

        # --- Example Logic (Placeholder) ---
        if len(positions) == 0:
            # 3. If no positions, open base grid (e.g., a BUY)
            print(f"[{self.symbol}] No positions. Opening base grid BUY order.")
            self._open_order(mt5.ORDER_TYPE_BUY, tick.ask)
        
        else:
            # 4. If positions exist, check if new level is needed
            # (This is a simplified example for a BUY grid)
            last_order_price = positions[-1].price_open
            
            if tick.bid < (last_order_price - self.grid_spacing):
                print(f"[{self.symbol}] Price dropped. Opening new grid BUY order.")
                self._open_order(mt5.ORDER_TYPE_BUY, tick.ask)
            
            # 5. Check for aggregate Take Profit
            # (You would calculate total profit of all positions here)
            # ...

    def _open_order(self, order_type, price):
        """Helper function to send a trade order"""
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": self.symbol,
            "volume": self.lot_size,
            "type": order_type,
            "price": price,
            "sl": 0.0,
            "tp": 0.0,
            "magic": self.magic,
            "comment": "python_grid_ea",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_FOK,
        }
        
        result = mt5.order_send(request)
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            print(f"[{self.symbol}] Order send failed, retcode={result.retcode}")
        else:
            print(f"[{self.symbol}] Order sent successfully, ticket={result.order}")

    def run(self):
        """
        The main EA loop for this specific instance.
        This will be run inside its own process.
        """
        if not self.start_connection():
            return # Stop if we can't connect

        try:
            while self._running:
                # Only run logic on a new bar
                if self._check_for_new_bar():
                    print(f"[{self.symbol}] New bar detected. Running grid logic...")
                    self._manage_grid()
                
                time.sleep(1) # Wait 1 second before checking again

        except KeyboardInterrupt:
            # This allows us to stop the EA with Ctrl+C
            self._running = False
        finally:
            self.stop_connection()

# ------------------------------------------------------------------
# PART 2: The Multiprocessing Runner
# ------------------------------------------------------------------

def run_ea_instance(config):
    """
    This is the target function for each new process.
    It creates and runs one EA instance.
    """
    ea = GridTraderEA(
        symbol=config["symbol"],
        timeframe=config["timeframe"],
        lot_size=config["lot_size"],
        grid_spacing_pips=config["grid_spacing_pips"],
        magic_number=config["magic_number"]
    )
    ea.run() # Start the EA's main loop

# --- This 'if' block is ESSENTIAL for multiprocessing to work ---
if __name__ == "__main__":

    # --- Configuration for all EAs we want to run ---
    ea_configs = [
        {
            "symbol": "EURUSD", 
            "timeframe": mt5.TIMEFRAME_M1, 
            "lot_size": 0.01,
            "grid_spacing_pips": 20,
            "magic_number": 1001
        },
        {
            "symbol": "GBPUSD", 
            "timeframe": mt5.TIMEFRAME_M1, 
            "lot_size": 0.01,
            "grid_spacing_pips": 25,
            "magic_number": 1002
        },
        {
            "symbol": "AUDUSD", 
            "timeframe": mt5.TIMEFRAME_M1, 
            "lot_size": 0.01,
            "grid_spacing_pips": 20,
            "magic_number": 1003
        }
    ]

    print("--- Starting Multiple EAs using Multiprocessing ---")
    
    processes = []

    # Create and start one process for each EA configuration
    for config in ea_configs:
        p = Process(target=run_ea_instance, args=(config,))
        processes.append(p)
        p.start()
        print(f"Started process for {config['symbol']} (PID: {p.pid})...")

    # Wait for all processes to finish (or be interrupted by Ctrl+C)
    try:
        for p in processes:
            p.join()
    except KeyboardInterrupt:
        print("\n[Main] Shutdown signal received (Ctrl+C). Terminating all processes...")
        for p in processes:
            p.terminate() # Force stop all child processes
        print("[Main] All EAs stopped.")
