"""
Tick Processing Engine
Real-time position management for all clients
"""
import asyncio
import time
from datetime import datetime
from typing import Dict, List
import motor.motor_asyncio
from bson import ObjectId

class TickProcessor:
    def __init__(self, db_client):
        self.db = db_client
        self.positions_collection = self.db.positions
        self.is_running = False
        self.current_nifty_price = None
        self.price_lock = asyncio.Lock()

    async def get_current_market_price(self):
        """Fetch current Nifty LTP from market feed"""
        # TODO: Integrate with actual market data source
        # For now, mock data
        return 26850.0

    async def get_all_open_positions(self) -> List[Dict]:
        """Fetch all open positions from MongoDB"""
        cursor = self.positions_collection.find({
            "status": "open",
            "position_state.position_open": True
        })
        return await cursor.to_list(length=None)

    async def calculate_pnl(self, position: Dict, current_price: float) -> float:
        """Calculate P&L for a specific position"""
        entry_price = position["position_state"]["entry_nifty"]
        return current_price - entry_price

    def should_exit_position(self, pnl: float, position: Dict) -> bool:
        """Determine if position should be exited based on rules"""
        # Example rules (adjust as needed)
        entry_days = (datetime.now() - position["position_state"]["entry_time"]).days

        # Rule 1: Profit target
        if pnl >= position.get("profit_target", 300):
            return True

        # Rule 2: Stop loss
        if pnl <= position.get("stop_loss", -150):
            return True

        # Rule 3: Time-based exit (e.g., max 30 days)
        if entry_days >= position.get("max_holding_days", 30):
            return True

        # Add more rules as needed
        return False

    async def exit_position(self, client_code: str, exit_price: float, exit_reason: str):
        """Execute exit for a specific client"""
        try:
            # Update position in database
            update_result = await self.positions_collection.update_one(
                {"client_code": client_code, "status": "open"},
                {
                    "$set": {
                        "status": "closed",
                        "position_state.position_open": False,
                        "exit_time": datetime.now(),
                        "exit_price": exit_price,
                        "exit_reason": exit_reason,
                        "updated_at": datetime.now()
                    }
                }
            )

            if update_result.modified_count > 0:
                print(f"✅ Position closed for {client_code} @ {exit_price} - {exit_reason}")

                # TODO: Trigger notifications
                # await self.send_notification(client_code, f"Position closed: {exit_reason}")

                # TODO: Update dashboard in real-time
                # await self.update_client_dashboard(client_code)

                return True
            return False

        except Exception as e:
            print(f"❌ Error exiting position for {client_code}: {e}")
            return False

    async def process_single_position(self, position: Dict, current_price: float):
        """Process a single client's position"""
        try:
            client_code = position["client_code"]

            # Calculate P&L
            pnl = await self.calculate_pnl(position, current_price)

            # Apply masking logic to P&L (if needed)
            masked_pnl = self.apply_masking(pnl, client_code)

            # Check exit conditions
            if self.should_exit_position(pnl, position):
                exit_reason = f"PNL reached {pnl:.2f}"
                await self.exit_position(client_code, current_price, exit_reason)
            else:
                # Update running P&L in database
                await self.positions_collection.update_one(
                    {"_id": position["_id"]},
                    {
                        "$set": {
                            "current_pnl": masked_pnl,
                            "current_price": current_price,
                            "updated_at": datetime.now()
                        }
                    }
                )
                # print(f"📊 {client_code}: P&L {masked_pnl:.2f} (Actual: {pnl:.2f})")

        except Exception as e:
            print(f"❌ Error processing {position.get('client_code', 'UNKNOWN')}: {e}")

    def apply_masking(self, pnl: float, client_code: str) -> float:
        """Apply masking logic to hide actual P&L"""
        # TODO: Integrate your masking logic here
        # For now, simple offset based on client code
        import hashlib
        hash_val = int(hashlib.md5(client_code.encode()).hexdigest(), 16)
        offset = (hash_val % 100) - 50  # Random offset between -50 to +50
        return pnl + offset

    async def process_all_positions(self):
        """Main processing function for all open positions"""
        try:
            # Get current market price
            async with self.price_lock:
                self.current_nifty_price = await self.get_current_market_price()

            # Get all open positions
            open_positions = await self.get_all_open_positions()

            if not open_positions:
                # print("📭 No open positions found")
                return

            print(f"🔄 Processing {len(open_positions)} open positions @ {self.current_nifty_price}")

            # Process each position concurrently
            tasks = []
            for position in open_positions:
                task = self.process_single_position(position, self.current_nifty_price)
                tasks.append(task)

            # Run all tasks concurrently
            await asyncio.gather(*tasks, return_exceptions=True)

        except Exception as e:
            print(f"❌ Error in process_all_positions: {e}")

    async def start_processing_loop(self, interval_seconds: int = 60):
        """Start the main processing loop"""
        self.is_running = True
        print(f"🚀 Starting tick processor (Interval: {interval_seconds}s)")

        while self.is_running:
            try:
                start_time = time.time()

                # Process all positions
                await self.process_all_positions()

                # Calculate processing time
                processing_time = time.time() - start_time

                # Wait for next iteration
                if interval_seconds > processing_time:
                    await asyncio.sleep(interval_seconds - processing_time)
                else:
                    print(f"⚠️ Processing took longer ({processing_time:.2f}s) than interval")

            except KeyboardInterrupt:
                print("\n🛑 Stopping tick processor...")
                self.is_running = False
                break
            except Exception as e:
                print(f"❌ Error in processing loop: {e}")
                await asyncio.sleep(5)  # Wait before retry

    async def stop_processing(self):
        """Stop the processing loop"""
        self.is_running = False
        print("⏹️ Tick processor stopped")

# Factory function
async def create_tick_processor(mongo_uri: str, db_name: str):
    """Create and initialize tick processor"""
    client = motor.motor_asyncio.AsyncIOMotorClient(mongo_uri)
    db = client[db_name]
    return TickProcessor(db)